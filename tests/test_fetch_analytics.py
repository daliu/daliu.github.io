"""Synthetic site and game reports with no credentials or network access."""
import io
import json
import pathlib
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, mock_open, patch

SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "scripts"


class Filter(SimpleNamespace):
    class StringFilter(SimpleNamespace):
        MatchType = SimpleNamespace(EXACT="EXACT")

    InListFilter = SimpleNamespace


class OrderBy(SimpleNamespace):
    DimensionOrderBy = MetricOrderBy = SimpleNamespace


class SiteReportsTest(unittest.TestCase):
    def setUp(self):
        types = SimpleNamespace(
            DateRange=SimpleNamespace, Dimension=SimpleNamespace, Metric=SimpleNamespace,
            Filter=Filter, FilterExpression=SimpleNamespace, FilterExpressionList=SimpleNamespace,
            OrderBy=OrderBy, RunReportRequest=SimpleNamespace,
        )
        modules = {
            "google.analytics.data_v1beta": SimpleNamespace(BetaAnalyticsDataClient=Mock()),
            "google.analytics.data_v1beta.types": types,
            "google.oauth2": SimpleNamespace(service_account=Mock()),
        }
        self.enterContext(patch.dict(sys.modules, modules))
        self.enterContext(patch.object(sys, "path", [str(SCRIPTS), *sys.path]))
        import fetch_analytics
        self.exporter = fetch_analytics
        self.requests = []

    def export(self, day, previous=None, views=0, game_events=0, history=None):
        self.requests.clear()

        def report(request):
            self.requests.append(request)
            rows = []
            if [d.name for d in request.dimensions] == ["date"]:
                end = request.date_ranges[0].end_date.replace("-", "")
                if request.limit == 1 and history:
                    if isinstance(history, Exception):
                        raise history
                    rows.append(SimpleNamespace(
                        dimension_values=[SimpleNamespace(value=history)],
                        metric_values=[SimpleNamespace(value="7")],
                    ))
                elif views or end == history:
                    rows.append(SimpleNamespace(
                        dimension_values=[SimpleNamespace(value=end)],
                        metric_values=[SimpleNamespace(value=str(v)) for v in (1, 1, views or 7, 1, 5, 0, 1)],
                    ))
            if not request.dimensions:
                rows.append(SimpleNamespace(
                    dimension_values=[],
                    metric_values=[SimpleNamespace(value=1), SimpleNamespace(value=game_events)],
                ))
            return SimpleNamespace(rows=rows, row_count=len(rows), metadata=SimpleNamespace())

        def load(path, default):
            if path == self.exporter.OUTPUT_PATH and previous is not None:
                return previous.copy()
            return default

        log = io.StringIO()
        now = datetime(2026, 12, day, tzinfo=timezone.utc)
        output = mock_open()()

        def open_file(path, mode):
            return output if path == self.exporter.OUTPUT_PATH else mock_open()()

        with (patch.object(self.exporter, "get_client", return_value=SimpleNamespace(run_report=report)),
              patch.object(self.exporter, "load_json", side_effect=load),
              patch.object(self.exporter, "datetime", SimpleNamespace(now=lambda tz: now)),
              patch("os.makedirs"), patch("builtins.open", side_effect=open_file),
              redirect_stdout(log)):
            self.exporter.main()
        self.log = log.getvalue()
        return json.loads("".join(call.args[0] for call in output.write.call_args_list))

    def test_site_queries_ignore_wrong_property_and_game_stays_separate(self):
        with patch.dict("os.environ", {"GA4_PROPERTY_ID": "12345"}):
            result = self.export(1, views=7, game_events=3)
        self.assertEqual(result["site_source"], {"property_id": "530194999", "hostname": "daliu.github.io"})
        self.assertEqual(result["site_status"], "ok")
        self.assertEqual(result["site_updated"], result["updated"])
        self.assertEqual(result["date_range"], {"start": "2026-09-03", "end": "2026-12-01"})
        self.assertEqual(result["totals"]["total_pageviews"], 7)
        self.assertEqual(result["countermeasure"]["events"], 3)
        site_queries = [r for r in self.requests if hasattr(r.dimension_filter, "filter")]
        self.assertEqual(len(site_queries), 13)
        for request in site_queries:
            self.assertEqual(request.property, "properties/530194999")
            host = request.dimension_filter.filter
            self.assertEqual(host.field_name, "hostName")
            self.assertEqual(host.string_filter.match_type, "EXACT")
            self.assertEqual(host.string_filter.value, "daliu.github.io")
        for request in self.requests[-5:]:
            host = request.dimension_filter.and_group.expressions[0].filter
            self.assertEqual(host.string_filter.value, "aygen.us")

    def test_empty_windows_keep_site_snapshot_and_refresh_game_until_recovery(self):
        with patch.dict("os.environ", {}, clear=True):
            original = self.export(1, views=7)
            previous = original
            for day in (2, 3):
                previous = self.export(day, previous, game_events=day)
                self.assertIn("::warning::", self.log)
                self.assertEqual(previous["site_status"], "stale")
                self.assertEqual(previous["site_updated"], original["updated"])
                self.assertEqual(previous["updated"], f"2026-12-0{day}T00:00:00Z")
                self.assertEqual(previous["date_range"], original["date_range"])
                self.assertEqual(previous["daily"], original["daily"])
                self.assertEqual(previous["totals"], original["totals"])
                self.assertEqual(previous["countermeasure"]["events"], day)
                self.assertEqual(previous["countermeasure"]["date_range"]["end"], f"2026-12-0{day}")
            recovered = self.export(4, previous, views=12)
            self.assertEqual(recovered["site_status"], "ok")
            self.assertEqual(recovered["site_updated"], recovered["updated"])
            self.assertEqual(recovered["totals"]["total_pageviews"], 12)

    def test_empty_window_rejects_legacy_and_mismatched_snapshots(self):
        valid = self.export(1, views=7)
        cases = {
            "first run": None,
            "legacy": {"daily": valid["daily"], "updated": valid["updated"]},
            "wrong property": dict(valid, site_source={"property_id": "12345", "hostname": "daliu.github.io"}),
            "wrong host": dict(valid, site_source={"property_id": "530194999", "hostname": "aygen.us"}),
        }
        for name, previous in cases.items():
            with self.subTest(name=name):
                result = self.export(2, previous, game_events=4)
                self.assertEqual(result["site_status"], "empty")
                self.assertIsNone(result["site_updated"])
                self.assertEqual(result["daily"], [])
                self.assertNotIn("totals", result)
                self.assertEqual(result["countermeasure"]["events"], 4)
                self.assertIn("::warning::", self.log)

    def test_recover_older_site_window_then_reuse_until_fresh(self):
        result = self.export(1, history="20260514", game_events=3)
        self.assertEqual(result["site_status"], "historical")
        self.assertEqual(result["site_updated"], result["updated"])
        self.assertEqual(result["date_range"], {"start": "2026-02-14", "end": "2026-05-14"})
        self.assertEqual(result["totals"]["total_pageviews"], 7)
        self.assertEqual(result["countermeasure"]["date_range"]["end"], "2026-12-01")
        self.assertIn("::warning::", self.log)
        lookup = self.requests[1]
        self.assertEqual(lookup.property, "properties/530194999")
        host = lookup.dimension_filter.filter
        self.assertEqual((host.field_name, host.string_filter.match_type, host.string_filter.value),
                         ("hostName", "EXACT", "daliu.github.io"))
        self.assertEqual([d.name for d in lookup.dimensions], ["date"])
        self.assertEqual([m.name for m in lookup.metrics], ["screenPageViews"])
        self.assertEqual(lookup.limit, 1)
        self.assertTrue(lookup.order_bys[0].desc)
        self.assertEqual(lookup.order_bys[0].dimension.dimension_name, "date")
        self.assertEqual(lookup.date_ranges[0], SimpleNamespace(start_date="2025-12-02", end_date="2026-09-02"))
        for request in self.requests[2:-5]:
            period = request.date_ranges[0]
            expected_start = "2026-04-15" if [d.name for d in request.dimensions] == ["hour"] else "2026-02-14"
            self.assertEqual((period.start_date, period.end_date), (expected_start, "2026-05-14"))

        retained = self.export(2, result, game_events=4)
        self.assertEqual(len(self.requests), 6)
        self.assertEqual(retained["site_status"], "historical")
        self.assertEqual(retained["site_updated"], result["site_updated"])
        self.assertEqual(retained["countermeasure"]["events"], 4)
        fresh = self.export(3, retained, views=9)
        self.assertEqual(fresh["site_status"], "ok")
        self.assertEqual(fresh["site_updated"], fresh["updated"])
        self.assertEqual(fresh["totals"]["total_pageviews"], 9)

    def test_history_failure_keeps_game_and_hides_provider_details(self):
        result = self.export(1, history=RuntimeError("private provider detail"), game_events=3)
        self.assertEqual(result["site_status"], "empty")
        self.assertEqual(result["countermeasure"]["events"], 3)
        self.assertIn("::warning::", self.log)
        self.assertNotIn("private provider detail", self.log)


if __name__ == "__main__":
    unittest.main()
