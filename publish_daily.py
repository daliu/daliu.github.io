#!/usr/bin/env python3
"""Publish daily AutoTrader email to daliu.github.io.

Usage:
    python publish_daily.py --date 2026-02-18 --source /tmp/email_preview_secret.html
    python publish_daily.py                    # defaults to today, /tmp/email_preview_secret.html
    python publish_daily.py --no-push          # skip git commit/push
"""

import argparse
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DAILY_DIR = os.path.join(SCRIPT_DIR, "autotrader", "daily")
EMAILS_DIR = os.path.join(DAILY_DIR, "emails")
INDEX_PATH = os.path.join(DAILY_DIR, "index.html")

ENTRY_START = "<!-- DAILY-ENTRIES -->"
ENTRY_END = "<!-- /DAILY-ENTRIES -->"
DEFAULT_DESCRIPTION = "Archived market report and research context"

# Grep-able marker for the daily chain / log review. Detection only: a warning
# never blocks a publish unless --strict-freshness is passed explicitly.
FRESHNESS_WARNING_PREFIX = "PUBLISH-FRESHNESS-WARNING"


def parse_args():
    parser = argparse.ArgumentParser(description="Publish daily email to GitHub Pages")
    parser.add_argument(
        "--date",
        default=datetime.now().strftime("%Y-%m-%d"),
        help="Date in YYYY-MM-DD format (default: today)",
    )
    parser.add_argument(
        "--source",
        default="/tmp/email_preview_secret.html",
        help="Path to source email HTML (default: /tmp/email_preview_secret.html)",
    )
    parser.add_argument(
        "--no-push", action="store_true", help="Skip git commit and push"
    )
    parser.add_argument(
        "--placeholder",
        action="store_true",
        help="Generate a placeholder page for --date instead of publishing a real email",
    )
    parser.add_argument(
        "--backfill-gaps",
        action="store_true",
        help="Scan index for trading-day gaps and generate placeholder pages for each",
    )
    parser.add_argument(
        "--regenerate-wrappers",
        action="store_true",
        help="Regenerate all wrapper HTML pages with the latest template",
    )
    parser.add_argument(
        "--strict-freshness",
        action="store_true",
        help=(
            "Exit non-zero instead of only warning when the payload looks "
            "stale (byte-identical to the previous day, missing today's date, "
            "or generated from an old preview file). Off by default so a false "
            "positive can never cost the day's page."
        ),
    )
    return parser.parse_args()


def extract_description(email_html):
    """Extract key stats from email HTML for the index card description."""
    # Strip HTML tags for easier text matching
    text = re.sub(r"<[^>]+>", " ", email_html)
    text = re.sub(r"\s+", " ", text)

    parts = []

    # Ticker count: "Total Tickers: 630"
    m = re.search(r"Total Tickers\s*:\s*(\d+)", text)
    if m:
        parts.append(f"{m.group(1)} tickers analyzed")

    # Fear & Greed - Stock Market: "Stock Market: 40/100 - FEAR"
    m = re.search(r"Stock Market\s*:\s*(\d+)/100\s*[-\u2013]\s*([A-Z][A-Z ]*)", text)
    if m:
        score, label = m.group(1), m.group(2).strip()
        parts.append(f"Market sentiment: {label.title()} ({score}/100)")

    # Fear & Greed - Crypto: "Crypto Market: 9/100 - EXTREME FEAR"
    m = re.search(
        r"Crypto(?:\s+Market)?\s*:\s*(\d+)/100\s*[-\u2013]\s*([A-Z][A-Z ]*)", text
    )
    if m:
        score, label = m.group(1), m.group(2).strip()
        parts.append(f"Crypto: {label.title()} ({score}/100)")

    # Congress trades: "50 trades in last 14 days"
    m = re.search(r"(\d+)\s+trades?\s+in\s+last\s+\d+\s+days?", text)
    if m:
        parts.append(f"{m.group(1)} congress trades tracked")

    return (
        " &middot; ".join(parts)
        if parts
        else DEFAULT_DESCRIPTION
    )


def format_date_display(date_obj):
    """Format date as 'February 18, 2026 &middot; Wednesday'."""
    return f"{date_obj.strftime('%B')} {date_obj.day}, {date_obj.year} &middot; {date_obj.strftime('%A')}"


def format_month_header(date_obj):
    """Format month header like 'February 2026'."""
    return f"{date_obj.strftime('%B')} {date_obj.year}"


def generate_wrapper_page(date_str, date_obj):
    """Generate the wrapper HTML page for a daily email."""
    month_name = date_obj.strftime("%B")
    day = date_obj.day
    year = date_obj.year
    short_month = date_obj.strftime("%b")

    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta http-equiv="content-type" content="text/html; charset=UTF-8">
  <title>Archived Report — {short_month} {day}, {year} — MoneySignals</title>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="MoneySignals archived market report for {month_name} {day}, {year}">
  <meta property="og:title" content="MoneySignals — {month_name} {day}, {year} Archived Report">
  <meta property="og:description" content="MoneySignals archived market report for {month_name} {day}, {year}">
  <meta property="og:type" content="article">
  <meta property="og:url" content="https://daliu.github.io/autotrader/daily/{date_str}.html">
  <meta property="og:image" content="https://daliu.github.io/images/og-card.png">
  <meta name="twitter:card" content="summary">
  <link rel="canonical" href="https://daliu.github.io/autotrader/daily/{date_str}.html">
  <link rel="icon" type="image/svg+xml" href="../../favicon.svg">
  <!-- Google Analytics (GA4) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=GT-WK5N6S6F"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'GT-WK5N6S6F');
  </script>
  <link rel="stylesheet" href="../../Bootstrap%20Theme%20Company%20Page_files/bootstrap.css">
  <link href="../../Bootstrap%20Theme%20Company%20Page_files/css_002.css" rel="stylesheet" type="text/css">
  <link href="../../Bootstrap%20Theme%20Company%20Page_files/css.css" rel="stylesheet" type="text/css">
  <script src="../../Bootstrap%20Theme%20Company%20Page_files/jquery.js"></script>
  <script src="../../Bootstrap%20Theme%20Company%20Page_files/bootstrap.js"></script>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css">
  <style>
  body {{
      font: 400 15px Lato, sans-serif;
      line-height: 1.8;
      color: #818181;
  }}
  p {{ font-size: 16px; }}
  .bg-1 {{ background-color: #1abc9c; color: #ffffff; }}
  .bg-2 {{ background-color: #474e5d; color: #ffffff; }}
  .bg-3 {{ background-color: #ffffff; color: #555555; }}
  .bg-4 {{ background-color: #2f2f2f; color: #fff; }}
  h2 {{
      font-size: 24px;
      text-transform: uppercase;
      color: #303030;
      font-weight: 600;
      margin-bottom: 30px;
  }}
  .navbar {{
      margin-bottom: 0;
      background-color: #2f2f2f;
      z-index: 9999;
      border: 0;
      font-size: 12px !important;
      line-height: 1.42857143 !important;
      letter-spacing: 4px;
      border-radius: 0;
      font-family: Montserrat, sans-serif;
  }}
  .navbar li a, .navbar .navbar-brand {{ color: #fff !important; }}
  .navbar-nav li a:hover, .navbar-nav li.active a {{
      color: #1abc9c !important;
      background-color: #fff !important;
  }}
  .navbar-default .navbar-toggle {{ border-color: transparent; color: #fff !important; }}
  .navbar-default .navbar-nav > .open > a,
  .navbar-default .navbar-nav > .open > a:hover,
  .navbar-default .navbar-nav > .open > a:focus {{ background-color: #3a3a3a !important; color: #1abc9c !important; }}
  .navbar-default .navbar-nav .dropdown-menu {{ background-color: #2f2f2f; border: 1px solid #444; box-shadow: 0 4px 12px rgba(0,0,0,0.3); }}
  .navbar-default .navbar-nav .dropdown-menu > li > a {{ color: #fff !important; padding: 8px 20px; background-color: #2f2f2f !important; }}
  .navbar-default .navbar-nav .dropdown-menu > li > a:hover,
  .navbar-default .navbar-nav .dropdown-menu > li > a:focus {{ color: #1abc9c !important; background-color: #3a3a3a !important; }}
  .navbar-default .navbar-nav .dropdown-menu .divider {{ background-color: #444; }}
  .container-fluid {{ padding: 60px 50px; }}
  .section-divider {{
      width: 60px;
      height: 3px;
      background: #1abc9c;
      margin: 0 0 30px 0;
  }}
  .bg-grey {{ background-color: #f6f6f6; }}
  .email-iframe {{
      width: 100%;
      border: none;
      min-height: 600px;
      border-radius: 8px;
      box-shadow: 0 2px 12px rgba(0,0,0,0.08);
  }}
  .back-link {{
      display: inline-block;
      margin-bottom: 20px;
      color: #1abc9c;
      font-family: Montserrat, sans-serif;
      font-size: 13px;
      letter-spacing: 1px;
      text-decoration: none;
  }}
  .back-link:hover {{ color: #16a085; text-decoration: underline; }}
  .date-heading {{
      font-family: Montserrat, sans-serif;
      font-size: 14px;
      color: #1abc9c;
      text-transform: uppercase;
      letter-spacing: 2px;
      margin-bottom: 5px;
  }}
  @media screen and (max-width: 768px) {{
    .container-fluid {{ padding: 40px 20px; }}
  }}
  </style>
</head>
<body>

<nav class="navbar navbar-default navbar-fixed-top">
  <div class="container">
    <div class="navbar-header">
      <button type="button" class="navbar-toggle" data-toggle="collapse" data-target="#myNavbar">
        <span class="icon-bar"></span>
        <span class="icon-bar"></span>
        <span class="icon-bar"></span>
      </button>
      <a class="navbar-brand" href="https://moneysignals.us">MoneySignals</a>
    </div>
    <div class="collapse navbar-collapse" id="myNavbar">
      <ul class="nav navbar-nav navbar-right">
        <li><a href="index.html">Research Archive</a></li>
        <li><a href="https://moneysignals.us/#pricing">Pricing</a></li>
        <li><a href="https://moneysignals.us/track-record">Research Evidence</a></li>
        <li><a href="https://www.youtube.com/@investwithdave" target="_blank" rel="noopener noreferrer"><span class="fa fa-youtube-play"></span></a></li>
      </ul>
    </div>
  </div>
</nav>

<div style="height: 50px;"></div>

<div class="container-fluid">
  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
    <a href="index.html" class="back-link">&larr; Research Archive</a>
    <div id="day-nav" style="font-family: Montserrat, sans-serif; font-size: 12px; letter-spacing: 1px;">
      <a id="prev-day" href="#" style="color: #1abc9c; text-decoration: none; margin-right: 15px; display: none;">&larr; Prev</a>
      <a id="next-day" href="#" style="color: #1abc9c; text-decoration: none; display: none;">Next &rarr;</a>
    </div>
  </div>
  <div class="date-heading">{month_name} {day}, {year}</div>
  <h2>Archived Market Report</h2>
  <div class="section-divider"></div>
  <p>This dated report is preserved for reference. The archive includes research briefs and earlier forecast editions. Read each report with its original date, methods and limitations; historical picks are not current instructions or evidence of investment returns.</p>

  <iframe src="emails/{date_str}.html" class="email-iframe" id="emailFrame" title="Archived market report for {month_name} {day}, {year}"></iframe>
</div>

<footer class="container-fluid text-center" style="background: #2f2f2f; padding: 40px 50px; color: #95a5a6;">
  <div style="margin-bottom: 15px;">
    <a href="https://www.youtube.com/@investwithdave" target="_blank" rel="noopener noreferrer" style="color: #fff; margin: 0 12px; font-size: 20px;"><span class="fa fa-youtube-play"></span></a>
    <a href="mailto:dave@moneysignals.us" style="color: #fff; margin: 0 12px; font-size: 20px;"><span class="fa fa-envelope-o"></span></a>
  </div>
  <p style="margin-bottom: 5px;"><a href="https://moneysignals.us" style="color: #1abc9c;">MoneySignals.us</a> &middot; <a href="https://moneysignals.us/#pricing" style="color: #1abc9c;">Subscribe</a> &middot; <a href="https://moneysignals.us/terms" style="color: #1abc9c;">Terms</a> &middot; <a href="https://moneysignals.us/privacy" style="color: #1abc9c;">Privacy</a></p>
  <p style="font-size: 12px; margin-bottom: 4px;">Educational information only. Not financial advice.</p>
  <p style="font-size: 12px; margin-bottom: 0;">MoneySignals &copy; {year}</p>
</footer>

<script>
// Auto-resize iframe to fit content
function resizeIframe() {{
  var iframe = document.getElementById('emailFrame');
  try {{
    var height = iframe.contentWindow.document.documentElement.scrollHeight;
    iframe.style.height = height + 40 + 'px';
  }} catch(e) {{
    // Cross-origin fallback: set a generous default
    iframe.style.height = '3000px';
  }}
}}
document.getElementById('emailFrame').addEventListener('load', resizeIframe);

// Prev/Next day navigation
(function() {{
  var currentDate = '{date_str}';
  var parts = currentDate.split('-');
  var d = new Date(parseInt(parts[0]), parseInt(parts[1])-1, parseInt(parts[2]));

  function addDays(date, n) {{
    var result = new Date(date);
    result.setDate(result.getDate() + n);
    while (result.getDay() === 0 || result.getDay() === 6) {{
      result.setDate(result.getDate() + (n > 0 ? 1 : -1));
    }}
    return result;
  }}

  function fmt(date) {{
    return date.getFullYear() + '-' +
      String(date.getMonth()+1).padStart(2,'0') + '-' +
      String(date.getDate()).padStart(2,'0');
  }}

  var prev = addDays(d, -1);
  var next = addDays(d, 1);

  var prevLink = document.getElementById('prev-day');
  var prevUrl = fmt(prev) + '.html';
  var xhrPrev = new XMLHttpRequest();
  xhrPrev.open('HEAD', prevUrl, true);
  xhrPrev.onload = function() {{ if (xhrPrev.status === 200) {{ prevLink.href = prevUrl; prevLink.style.display = ''; }} }};
  xhrPrev.onerror = function() {{}};
  xhrPrev.send();

  var nextLink = document.getElementById('next-day');
  var nextUrl = fmt(next) + '.html';
  var xhr = new XMLHttpRequest();
  xhr.open('HEAD', nextUrl, true);
  xhr.onload = function() {{ if (xhr.status === 200) {{ nextLink.href = nextUrl; nextLink.style.display = ''; }} }};
  xhr.onerror = function() {{}};
  xhr.send();
}})();
</script>

</body></html>
"""


PLACEHOLDER_DESCRIPTION = "Report unavailable in this archive"

PLACEHOLDER_MESSAGE = (
    "No report is available in this archive for this date. "
    "This gap does not establish whether a report was generated or delivered elsewhere, "
    "why it is missing, or when publication resumed."
)


def _get_nyse_holidays():
    """Return a set of NYSE holiday date strings (YYYY-MM-DD) for 2025-2026.

    Attempts to use pandas_market_calendars if available; otherwise falls back
    to a hardcoded list of observed NYSE holidays.
    """
    try:
        import pandas_market_calendars as mcal

        nyse = mcal.get_calendar("NYSE")
        valid_days = nyse.valid_days(start_date="2025-01-01", end_date="2026-12-31")
        all_weekdays = set()
        current = datetime(2025, 1, 1)
        end = datetime(2026, 12, 31)
        while current <= end:
            if current.weekday() < 5:
                all_weekdays.add(current.strftime("%Y-%m-%d"))
            current += timedelta(days=1)
        valid_set = {d.strftime("%Y-%m-%d") for d in valid_days}
        return all_weekdays - valid_set
    except ImportError:
        pass

    # Hardcoded observed NYSE holidays for 2025-2026
    return {
        # 2025
        "2025-01-01",  # New Year's Day
        "2025-01-20",  # MLK Day
        "2025-02-17",  # Presidents Day
        "2025-04-18",  # Good Friday
        "2025-05-26",  # Memorial Day
        "2025-06-19",  # Juneteenth
        "2025-07-04",  # Independence Day
        "2025-09-01",  # Labor Day
        "2025-11-27",  # Thanksgiving
        "2025-12-25",  # Christmas
        # 2026
        "2026-01-01",  # New Year's Day
        "2026-01-19",  # MLK Day
        "2026-02-16",  # Presidents Day
        "2026-04-03",  # Good Friday
        "2026-05-25",  # Memorial Day
        "2026-06-19",  # Juneteenth
        "2026-07-03",  # Independence Day (observed)
        "2026-09-07",  # Labor Day
        "2026-11-26",  # Thanksgiving
        "2026-12-25",  # Christmas
    }


# Cache holidays at module level so the set is computed once per run
_NYSE_HOLIDAYS = None


def _nyse_holidays():
    global _NYSE_HOLIDAYS
    if _NYSE_HOLIDAYS is None:
        _NYSE_HOLIDAYS = _get_nyse_holidays()
    return _NYSE_HOLIDAYS


def is_trading_day(date_obj):
    """Return True if date_obj is an NYSE trading day (weekday and not a holiday)."""
    if date_obj.weekday() >= 5:  # Saturday or Sunday
        return False
    return date_obj.strftime("%Y-%m-%d") not in _nyse_holidays()


def find_trading_day_gaps(existing_dates):
    """Return a sorted list of YYYY-MM-DD strings for missing trading days.

    Finds all weekday gaps between the earliest and latest existing entries.
    """
    if len(existing_dates) < 2:
        return []

    sorted_dates = sorted(existing_dates)
    earliest = datetime.strptime(sorted_dates[0], "%Y-%m-%d")
    latest = datetime.strptime(sorted_dates[-1], "%Y-%m-%d")

    existing_set = set(existing_dates)
    gaps = []
    current = earliest + timedelta(days=1)
    while current < latest:
        if is_trading_day(current):
            ds = current.strftime("%Y-%m-%d")
            if ds not in existing_set:
                gaps.append(ds)
        current += timedelta(days=1)

    return sorted(gaps)


def find_gaps_since_last_entry(existing_dates, new_date_str):
    """Return trading-day gap strings between the latest existing entry and new_date_str."""
    if not existing_dates:
        return []

    latest_existing = max(existing_dates)
    latest_dt = datetime.strptime(latest_existing, "%Y-%m-%d")
    new_dt = datetime.strptime(new_date_str, "%Y-%m-%d")

    if new_dt <= latest_dt:
        return []

    gaps = []
    current = latest_dt + timedelta(days=1)
    while current < new_dt:
        if is_trading_day(current):
            ds = current.strftime("%Y-%m-%d")
            if ds not in existing_dates:
                gaps.append(ds)
        current += timedelta(days=1)

    return sorted(gaps)


def _previous_published_email(date_str, emails_dir=None):
    """Return (date_str, path) of the newest published email strictly before date_str.

    Returns (None, None) when there is nothing to compare against.
    """
    emails_dir = emails_dir or EMAILS_DIR
    if not os.path.isdir(emails_dir):
        return None, None

    candidates = []
    for path in glob.glob(os.path.join(emails_dir, "*.html")):
        name = os.path.basename(path)[: -len(".html")]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", name) and name < date_str:
            candidates.append((name, path))

    return max(candidates) if candidates else (None, None)


def check_publish_freshness(date_str, source_path, emails_dir=None, now=None):
    """Detect a stale payload *before* it is published. Detection only.

    Returns a list of human-readable warning strings; empty means "looks fresh".
    This NEVER raises and NEVER blocks a publish — by the time publish runs, the
    subscriber-critical inference+email path has already succeeded, so a false
    positive here must not cost the day's page. Callers print the warnings with
    FRESHNESS_WARNING_PREFIX so a wrapper script can grep for them.

    Three independent signals, calibrated against the 96 emails published
    through 2026-07-31 (autotrader repo, docs/PUBLISH_FRESHNESS.md):

    1. Byte-identical to the previously published email. 29 true positives,
       0 false positives — catches every day of the 2026-04-01..03 and
       2026-04-30..05-29 stale-republish runs, including day one.
    2. The publish date appears nowhere in the payload. A strict subset of (1)
       on that corpus, but an independent failure mode: it still fires when a
       stale payload picks up an incidental byte change.
    3. The source file was not written on the publish date, which is what the
       10:00 AM retry does when it re-publishes yesterday's preview file.
    """
    warnings = []
    try:
        if not os.path.exists(source_path):
            return []

        with open(source_path, "rb") as f:
            raw = f.read()
        html = raw.decode("utf-8", errors="replace")

        prev_date, prev_path = _previous_published_email(date_str, emails_dir)
        if prev_path:
            with open(prev_path, "rb") as f:
                prev_raw = f.read()
            if raw == prev_raw:
                digest = hashlib.md5(raw).hexdigest()[:12]
                warnings.append(
                    f"payload is byte-identical to the previously published "
                    f"email ({prev_date}, md5 {digest}) — the generator most "
                    f"likely did not run"
                )

        if date_str not in html:
            warnings.append(
                f"publish date {date_str} does not appear anywhere in the "
                f"payload — content is probably from an earlier day"
            )

        mtime = datetime.fromtimestamp(os.path.getmtime(source_path))
        if mtime.strftime("%Y-%m-%d") != date_str:
            age_hours = ((now or datetime.now()) - mtime).total_seconds() / 3600.0
            warnings.append(
                f"source {source_path} was last written "
                f"{mtime:%Y-%m-%d %H:%M} ({age_hours:.1f}h ago), not on "
                f"{date_str} — stale preview file"
            )
    except Exception as exc:  # never let the check break a publish
        return [
            f"freshness check failed to run "
            f"({exc.__class__.__name__}: {exc}); publishing anyway"
        ]

    return warnings


def generate_placeholder_wrapper_page(date_str, date_obj):
    """Generate a wrapper HTML page with a placeholder message instead of an iframe."""
    month_name = date_obj.strftime("%B")
    day = date_obj.day
    year = date_obj.year
    short_month = date_obj.strftime("%b")

    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta http-equiv="content-type" content="text/html; charset=UTF-8">
  <title>Report Unavailable — {short_month} {day}, {year} — MoneySignals</title>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="MoneySignals archive: report unavailable for {month_name} {day}, {year}">
  <meta property="og:title" content="MoneySignals — {month_name} {day}, {year} Report Unavailable">
  <meta property="og:description" content="MoneySignals archive: report unavailable for {month_name} {day}, {year}">
  <meta property="og:type" content="article">
  <meta property="og:url" content="https://daliu.github.io/autotrader/daily/{date_str}.html">
  <meta property="og:image" content="https://daliu.github.io/images/og-card.png">
  <meta name="twitter:card" content="summary">
  <link rel="canonical" href="https://daliu.github.io/autotrader/daily/{date_str}.html">
  <link rel="icon" type="image/svg+xml" href="../../favicon.svg">
  <!-- Google Analytics (GA4) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=GT-WK5N6S6F"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'GT-WK5N6S6F');
  </script>
  <link rel="stylesheet" href="../../Bootstrap%20Theme%20Company%20Page_files/bootstrap.css">
  <link href="../../Bootstrap%20Theme%20Company%20Page_files/css_002.css" rel="stylesheet" type="text/css">
  <link href="../../Bootstrap%20Theme%20Company%20Page_files/css.css" rel="stylesheet" type="text/css">
  <script src="../../Bootstrap%20Theme%20Company%20Page_files/jquery.js"></script>
  <script src="../../Bootstrap%20Theme%20Company%20Page_files/bootstrap.js"></script>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css">
  <style>
  body {{
      font: 400 15px Lato, sans-serif;
      line-height: 1.8;
      color: #818181;
  }}
  p {{ font-size: 16px; }}
  .bg-1 {{ background-color: #1abc9c; color: #ffffff; }}
  .bg-2 {{ background-color: #474e5d; color: #ffffff; }}
  .bg-3 {{ background-color: #ffffff; color: #555555; }}
  .bg-4 {{ background-color: #2f2f2f; color: #fff; }}
  h2 {{
      font-size: 24px;
      text-transform: uppercase;
      color: #303030;
      font-weight: 600;
      margin-bottom: 30px;
  }}
  .navbar {{
      margin-bottom: 0;
      background-color: #2f2f2f;
      z-index: 9999;
      border: 0;
      font-size: 12px !important;
      line-height: 1.42857143 !important;
      letter-spacing: 4px;
      border-radius: 0;
      font-family: Montserrat, sans-serif;
  }}
  .navbar li a, .navbar .navbar-brand {{ color: #fff !important; }}
  .navbar-nav li a:hover, .navbar-nav li.active a {{
      color: #1abc9c !important;
      background-color: #fff !important;
  }}
  .navbar-default .navbar-toggle {{ border-color: transparent; color: #fff !important; }}
  .navbar-default .navbar-nav > .open > a,
  .navbar-default .navbar-nav > .open > a:hover,
  .navbar-default .navbar-nav > .open > a:focus {{ background-color: #3a3a3a !important; color: #1abc9c !important; }}
  .navbar-default .navbar-nav .dropdown-menu {{ background-color: #2f2f2f; border: 1px solid #444; box-shadow: 0 4px 12px rgba(0,0,0,0.3); }}
  .navbar-default .navbar-nav .dropdown-menu > li > a {{ color: #fff !important; padding: 8px 20px; background-color: #2f2f2f !important; }}
  .navbar-default .navbar-nav .dropdown-menu > li > a:hover,
  .navbar-default .navbar-nav .dropdown-menu > li > a:focus {{ color: #1abc9c !important; background-color: #3a3a3a !important; }}
  .navbar-default .navbar-nav .dropdown-menu .divider {{ background-color: #444; }}
  .container-fluid {{ padding: 60px 50px; }}
  .section-divider {{
      width: 60px;
      height: 3px;
      background: #1abc9c;
      margin: 0 0 30px 0;
  }}
  .bg-grey {{ background-color: #f6f6f6; }}
  .placeholder-message {{
      background: #fff3cd;
      border: 1px solid #ffc107;
      border-left: 4px solid #ffc107;
      border-radius: 8px;
      padding: 40px;
      margin: 30px 0;
      text-align: center;
      color: #856404;
      font-size: 17px;
      line-height: 1.7;
  }}
  .placeholder-message .icon {{
      font-size: 48px;
      display: block;
      margin-bottom: 20px;
  }}
  .back-link {{
      display: inline-block;
      margin-bottom: 20px;
      color: #1abc9c;
      font-family: Montserrat, sans-serif;
      font-size: 13px;
      letter-spacing: 1px;
      text-decoration: none;
  }}
  .back-link:hover {{ color: #16a085; text-decoration: underline; }}
  .date-heading {{
      font-family: Montserrat, sans-serif;
      font-size: 14px;
      color: #1abc9c;
      text-transform: uppercase;
      letter-spacing: 2px;
      margin-bottom: 5px;
  }}
  @media screen and (max-width: 768px) {{
    .container-fluid {{ padding: 40px 20px; }}
  }}
  </style>
</head>
<body>

<nav class="navbar navbar-default navbar-fixed-top">
  <div class="container">
    <div class="navbar-header">
      <button type="button" class="navbar-toggle" data-toggle="collapse" data-target="#myNavbar">
        <span class="icon-bar"></span>
        <span class="icon-bar"></span>
        <span class="icon-bar"></span>
      </button>
      <a class="navbar-brand" href="https://moneysignals.us">MoneySignals</a>
    </div>
    <div class="collapse navbar-collapse" id="myNavbar">
      <ul class="nav navbar-nav navbar-right">
        <li><a href="index.html">Research Archive</a></li>
        <li><a href="https://moneysignals.us/#pricing">Pricing</a></li>
        <li><a href="https://moneysignals.us/track-record">Research Evidence</a></li>
        <li><a href="https://www.youtube.com/@investwithdave" target="_blank" rel="noopener noreferrer"><span class="fa fa-youtube-play"></span></a></li>
      </ul>
    </div>
  </div>
</nav>

<div style="height: 50px;"></div>

<div class="container-fluid">
  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
    <a href="index.html" class="back-link">&larr; Research Archive</a>
    <div id="day-nav" style="font-family: Montserrat, sans-serif; font-size: 12px; letter-spacing: 1px;">
      <a id="prev-day" href="#" style="color: #1abc9c; text-decoration: none; margin-right: 15px; display: none;">&larr; Prev</a>
      <a id="next-day" href="#" style="color: #1abc9c; text-decoration: none; display: none;">Next &rarr;</a>
    </div>
  </div>
  <div class="date-heading">{month_name} {day}, {year}</div>
  <h2>Report Unavailable</h2>
  <div class="section-divider"></div>

  <div class="placeholder-message">
    <span class="icon"><i class="fa fa-exclamation-triangle"></i></span>
    {PLACEHOLDER_MESSAGE}
  </div>
</div>

<footer class="container-fluid text-center" style="background: #2f2f2f; padding: 40px 50px; color: #95a5a6;">
  <div style="margin-bottom: 15px;">
    <a href="https://www.youtube.com/@investwithdave" target="_blank" rel="noopener noreferrer" style="color: #fff; margin: 0 12px; font-size: 20px;"><span class="fa fa-youtube-play"></span></a>
    <a href="mailto:dave@moneysignals.us" style="color: #fff; margin: 0 12px; font-size: 20px;"><span class="fa fa-envelope-o"></span></a>
  </div>
  <p style="margin-bottom: 5px;"><a href="https://moneysignals.us" style="color: #1abc9c;">MoneySignals.us</a> &middot; <a href="https://moneysignals.us/#pricing" style="color: #1abc9c;">Subscribe</a> &middot; <a href="https://moneysignals.us/terms" style="color: #1abc9c;">Terms</a> &middot; <a href="https://moneysignals.us/privacy" style="color: #1abc9c;">Privacy</a></p>
  <p style="font-size: 12px; margin-bottom: 4px;">Educational information only. Not financial advice.</p>
  <p style="font-size: 12px; margin-bottom: 0;">MoneySignals &copy; {year}</p>
</footer>

<script>
// Prev/Next day navigation
(function() {{
  var currentDate = '{date_str}';
  var parts = currentDate.split('-');
  var d = new Date(parseInt(parts[0]), parseInt(parts[1])-1, parseInt(parts[2]));

  function addDays(date, n) {{
    var result = new Date(date);
    result.setDate(result.getDate() + n);
    while (result.getDay() === 0 || result.getDay() === 6) {{
      result.setDate(result.getDate() + (n > 0 ? 1 : -1));
    }}
    return result;
  }}

  function fmt(date) {{
    return date.getFullYear() + '-' +
      String(date.getMonth()+1).padStart(2,'0') + '-' +
      String(date.getDate()).padStart(2,'0');
  }}

  var prev = addDays(d, -1);
  var next = addDays(d, 1);

  var prevLink = document.getElementById('prev-day');
  var prevUrl = fmt(prev) + '.html';
  var xhrPrev = new XMLHttpRequest();
  xhrPrev.open('HEAD', prevUrl, true);
  xhrPrev.onload = function() {{ if (xhrPrev.status === 200) {{ prevLink.href = prevUrl; prevLink.style.display = ''; }} }};
  xhrPrev.onerror = function() {{}};
  xhrPrev.send();

  var nextLink = document.getElementById('next-day');
  var nextUrl = fmt(next) + '.html';
  var xhr = new XMLHttpRequest();
  xhr.open('HEAD', nextUrl, true);
  xhr.onload = function() {{ if (xhr.status === 200) {{ nextLink.href = nextUrl; nextLink.style.display = ''; }} }};
  xhr.onerror = function() {{}};
  xhr.send();
}})();
</script>

</body></html>
"""


def generate_placeholder_html_file(date_str, date_obj):
    """Write the placeholder wrapper HTML for date_str. Does NOT update the index."""
    os.makedirs(DAILY_DIR, exist_ok=True)
    wrapper_path = os.path.join(DAILY_DIR, f"{date_str}.html")
    wrapper_html = generate_placeholder_wrapper_page(date_str, date_obj)
    with open(wrapper_path, "w", encoding="utf-8") as f:
        f.write(wrapper_html)
    print(f"  Generated placeholder: {wrapper_path}")


def publish_placeholder(date_str):
    """Publish a single placeholder page and update the index for the given date."""
    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
    generate_placeholder_html_file(date_str, date_obj)
    update_index(date_str, PLACEHOLDER_DESCRIPTION)
    update_sitemap()


def parse_existing_entries(index_html):
    """Parse existing entries from index.html between markers.

    Returns dict of date_str -> {'description': str}.
    """
    entries = {}
    start_idx = index_html.find(ENTRY_START)
    end_idx = index_html.find(ENTRY_END)

    if start_idx == -1 or end_idx == -1:
        return entries

    content = index_html[start_idx + len(ENTRY_START) : end_idx]

    # Find all update cards with their dates
    card_pattern = re.compile(
        r'<div class="update-card">\s*'
        r'<a href="(\d{4}-\d{2}-\d{2})\.html">\s*'
        r'<div class="update-date">.*?</div>\s*'
        r'<div class="update-title">.*?</div>\s*'
        r'<p class="update-desc">(.*?)</p>\s*'
        r"</a>\s*"
        r"</div>",
        re.DOTALL,
    )

    for match in card_pattern.finditer(content):
        date_str = match.group(1)
        description = match.group(2).strip()
        entries[date_str] = {"description": description}

    return entries


def generate_card(date_str, date_obj, description):
    """Generate an update card HTML block."""
    date_display = format_date_display(date_obj)
    return (
        f'  <div class="update-card">\n'
        f'    <a href="{date_str}.html">\n'
        f'      <div class="update-date">{date_display}</div>\n'
        f'      <div class="update-title">Archived Market Report</div>\n'
        f'      <p class="update-desc">{description}</p>\n'
        f"    </a>\n"
        f"  </div>"
    )


def generate_entries_html(entries):
    """Generate the full entries HTML from a dict of date_str -> info.

    Groups by month, sorted by date descending.
    """
    if not entries:
        return ""

    sorted_dates = sorted(entries.keys(), reverse=True)

    lines = []
    current_month = None

    for date_str in sorted_dates:
        date_obj = datetime.strptime(date_str, "%Y-%m-%d")
        month_key = (date_obj.year, date_obj.month)

        if month_key != current_month:
            month_header = format_month_header(date_obj)
            lines.append(
                f'\n  <h4 style="margin-top: 30px;">{month_header}</h4>'
            )
            current_month = month_key

        description = entries[date_str].get(
            "description", DEFAULT_DESCRIPTION
        )
        lines.append("")
        lines.append(generate_card(date_str, date_obj, description))

    return "\n".join(lines)


def update_index(date_str, description):
    """Update index.html with the new/updated entry."""
    try:
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            html = f.read()
    except FileNotFoundError:
        print(f"  Index file not found at {INDEX_PATH}, creating new index.")
        html = f"{ENTRY_START}\n  {ENTRY_END}"

    if ENTRY_START not in html or ENTRY_END not in html:
        print(f"ERROR: Markers not found in {INDEX_PATH}")
        print(f"  Expected: {ENTRY_START} and {ENTRY_END}")
        sys.exit(1)

    # Parse existing entries
    entries = parse_existing_entries(html)

    # Add/update the entry
    entries[date_str] = {"description": description}

    # Generate new entries HTML
    entries_html = generate_entries_html(entries)

    # Replace content between markers
    start_idx = html.find(ENTRY_START)
    end_idx = html.find(ENTRY_END)

    new_html = (
        html[: start_idx + len(ENTRY_START)] + entries_html + "\n  " + html[end_idx:]
    )

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write(new_html)

    print(f"  Updated {INDEX_PATH} ({len(entries)} entries)")


def _batch_update_index(new_entries):
    """Merge multiple new entries into index.html in a single read-write cycle.

    Args:
        new_entries: dict mapping date_str -> description for all dates to add/update.
    """
    try:
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            html = f.read()
    except FileNotFoundError:
        print(f"  Index file not found at {INDEX_PATH}, creating new index.")
        html = f"{ENTRY_START}\n  {ENTRY_END}"

    if ENTRY_START not in html or ENTRY_END not in html:
        print(f"ERROR: Markers not found in {INDEX_PATH}")
        sys.exit(1)

    entries = parse_existing_entries(html)
    for date_str, description in new_entries.items():
        entries[date_str] = {"description": description}

    entries_html = generate_entries_html(entries)
    start_idx = html.find(ENTRY_START)
    end_idx = html.find(ENTRY_END)
    new_html = (
        html[: start_idx + len(ENTRY_START)] + entries_html + "\n  " + html[end_idx:]
    )

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write(new_html)

    print(f"  Updated {INDEX_PATH} ({len(entries)} entries, {len(new_entries)} new)")


def update_sitemap():
    """Regenerate sitemap.xml with all daily page URLs."""
    sitemap_path = os.path.join(SCRIPT_DIR, "sitemap.xml")

    # Static pages
    static_pages = [
        {"loc": "https://daliu.github.io/", "priority": "1.0"},
        {"loc": "https://daliu.github.io/portfolio.html", "priority": "0.9"},
        {"loc": "https://daliu.github.io/resume/", "priority": "0.8"},
        {"loc": "https://daliu.github.io/publications.html", "priority": "0.8"},
        {"loc": "https://daliu.github.io/writing/", "priority": "0.8"},
        {"loc": "https://daliu.github.io/autotrader.html", "priority": "0.9"},
        {"loc": "https://daliu.github.io/health/", "priority": "0.7", "changefreq": "daily"},
        {"loc": "https://daliu.github.io/genomics/", "priority": "0.7"},
        {"loc": "https://daliu.github.io/genomics/eas-scz-landscape/", "priority": "0.6"},
        {"loc": "https://daliu.github.io/genomics/chip-prs-explorer/", "priority": "0.6"},
        {"loc": "https://daliu.github.io/analytics/", "priority": "0.7", "changefreq": "daily"},
        {"loc": "https://daliu.github.io/knowledge/", "priority": "0.7"},
        {"loc": "https://daliu.github.io/status/", "priority": "0.5"},
        {"loc": "https://daliu.github.io/now/", "priority": "0.6"},
        {"loc": "https://daliu.github.io/autotrader/daily/", "priority": "0.7", "changefreq": "daily"},
    ]

    # Get all daily pages from index
    if os.path.exists(INDEX_PATH):
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            entries = parse_existing_entries(f.read())
    else:
        entries = {}

    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']

    today = datetime.now().strftime("%Y-%m-%d")
    for page in static_pages:
        lines.append('  <url>')
        lines.append(f'    <loc>{page["loc"]}</loc>')
        lines.append(f'    <lastmod>{today}</lastmod>')
        if "changefreq" in page:
            lines.append(f'    <changefreq>{page["changefreq"]}</changefreq>')
        lines.append(f'    <priority>{page["priority"]}</priority>')
        lines.append('  </url>')

    for date_str in sorted(entries.keys(), reverse=True):
        lines.append('  <url>')
        lines.append(f'    <loc>https://daliu.github.io/autotrader/daily/{date_str}.html</loc>')
        lines.append(f'    <lastmod>{date_str}</lastmod>')
        lines.append(f'    <priority>0.5</priority>')
        lines.append('  </url>')

    lines.append('</urlset>')

    with open(sitemap_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"  Updated sitemap.xml ({len(entries)} daily pages)")


def refresh_patterns_program():
    """Regenerate the Patterns of Choice "research program" grid from the
    canonical manifest in the patterns-of-choice repo, so the public writeup
    can't drift as the research loop ships branches. Best-effort: a failure
    here never aborts the daily publish. Returns True only if index.html
    actually changed (so we don't sweep unrelated working-tree edits)."""
    script = os.path.join(SCRIPT_DIR, "scripts", "build_patterns_program.py")
    if not os.path.exists(script):
        return False
    try:
        result = subprocess.run(
            [sys.executable, script, "--remote"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception as exc:  # network/timeout/anything — never break the daily run
        print(f"  patterns-of-choice grid: skipped ({exc})")
        return False
    out = (result.stdout or result.stderr).strip()
    print(f"  patterns-of-choice grid: {out or 'no output'}")
    return result.returncode == 0 and out.startswith("wrote ")


def git_commit_and_push(commit_msg):
    """Commit publication files and sync without discarding local work/history."""
    os.chdir(SCRIPT_DIR)

    def checked(*args):
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True)

    # This checkout feeds the public master branch. Refuse an unfinished or
    # differently configured checkout rather than publishing the wrong branch.
    if checked("symbolic-ref", "--short", "HEAD").stdout.strip() != "master":
        raise RuntimeError("Publish requires the master branch; checkout left unchanged")
    if checked("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}").stdout.strip() != "origin/master":
        raise RuntimeError("Publish requires origin/master upstream; checkout left unchanged")
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        path = checked("rev-parse", "--git-path", marker).stdout.strip()
        if os.path.exists(path):
            raise RuntimeError("Publish refused an unfinished Git operation; resolve it first")
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], capture_output=True)
    if staged.returncode == 1:
        raise RuntimeError("Publish refused pre-existing staged changes; index left unchanged")
    staged.check_returncode()
    dirty = checked("diff", "--name-only", "-z").stdout.split("\0")
    if any(name and name != "sitemap.xml" and not name.startswith("autotrader/daily/") for name in dirty):
        raise RuntimeError("Publish refused unrelated tracked edits; no stash or reset performed")

    add_paths = ["autotrader/daily/", "sitemap.xml"]
    if refresh_patterns_program():
        add_paths.append("patterns-of-choice/index.html")
    checked("add", "--", *add_paths)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], capture_output=True)
    if staged.returncode == 1:
        checked("commit", "-m", commit_msg)
    else:
        staged.check_returncode()
        print("  No new publication changes; checking synchronization")
    # A writer may have changed another tracked file after preflight. Never stash
    # it to make the rebase proceed. Untracked files are left to Git's collision checks.
    checked("diff", "--quiet")
    before_sync = checked("rev-parse", "HEAD").stdout.strip()
    rebased = subprocess.run(["git", "pull", "--rebase"], capture_output=True, text=True)
    if rebased.returncode != 0:
        active = any(os.path.exists(checked("rev-parse", "--git-path", marker).stdout.strip())
                     for marker in ("rebase-merge", "rebase-apply"))
        if active:
            checked("rebase", "--abort")
        restored = checked("rev-parse", "HEAD").stdout.strip() == before_sync
        detail = "local commits retained" if restored else "HEAD changed; inspect the checkout before retrying"
        raise RuntimeError(f"Publish synchronization failed ({detail}): {rebased.stderr[:200]}")
    # Retry a previously committed but unpushed report even when there is no new
    # diff. A push failure is a nonzero failure, never a successful publication.
    checked("push", "origin", "HEAD:refs/heads/master")
    print("  Pushed to GitHub!")


def main():
    args = parse_args()

    # --- Mode: --regenerate-wrappers ---
    if args.regenerate_wrappers:
        print("Regenerating all daily wrapper pages...")
        import glob
        pages = glob.glob(os.path.join(DAILY_DIR, "2*.html"))
        count = 0
        for page_path in sorted(pages):
            date_str = os.path.basename(page_path).replace(".html", "")
            try:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                continue

            email_path = os.path.join(EMAILS_DIR, f"{date_str}.html")
            if os.path.exists(email_path):
                # Real email page — regenerate wrapper with iframe
                wrapper_html = generate_wrapper_page(date_str, date_obj)
            else:
                # Placeholder page
                wrapper_html = generate_placeholder_wrapper_page(date_str, date_obj)

            with open(page_path, "w", encoding="utf-8") as f:
                f.write(wrapper_html)
            count += 1

        print(f"  Regenerated {count} wrapper pages")

        # Also update sitemap
        update_sitemap()

        if not args.no_push:
            git_commit_and_push(f"daily: regenerate {count} wrapper pages with updated template")
        return

    # --- Mode: --backfill-gaps ---
    if args.backfill_gaps:
        print("Scanning index for trading-day gaps...")

        if not os.path.exists(INDEX_PATH):
            print(f"ERROR: Index file not found: {INDEX_PATH}")
            sys.exit(1)

        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            index_html = f.read()

        existing = parse_existing_entries(index_html)
        if len(existing) < 2:
            print("  Not enough entries to detect gaps (need at least 2).")
            sys.exit(0)

        gaps = find_trading_day_gaps(set(existing.keys()))
        if not gaps:
            print("  No trading-day gaps found. All good!")
            sys.exit(0)

        # Safety limit to prevent runaway backfills
        MAX_BACKFILL = 30
        if len(gaps) > MAX_BACKFILL:
            print(f"  WARNING: {len(gaps)} gaps found, limiting to most recent {MAX_BACKFILL}")
            gaps = gaps[-MAX_BACKFILL:]

        print(f"  Found {len(gaps)} gap(s): {', '.join(gaps)}")

        # Phase 1: Generate all placeholder HTML files (no index I/O)
        for gap_date in gaps:
            date_obj = datetime.strptime(gap_date, "%Y-%m-%d")
            generate_placeholder_html_file(gap_date, date_obj)

        # Phase 2: Single batch index update (one read-write cycle)
        _batch_update_index({ds: PLACEHOLDER_DESCRIPTION for ds in gaps})

        # Phase 3: Update sitemap
        update_sitemap()

        # Git commit and push
        if not args.no_push:
            print("  Committing and pushing...")
            git_commit_and_push(f"daily: backfill {len(gaps)} archive gap placeholder(s)")
        else:
            print("  Skipping git (--no-push)")

        print(f"\nDone! Backfilled {len(gaps)} placeholder(s).")
        return

    # --- Mode: --placeholder ---
    if args.placeholder:
        # Validate date
        try:
            date_obj = datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            print(f"ERROR: Invalid date format '{args.date}'. Use YYYY-MM-DD.")
            sys.exit(1)

        date_str = args.date
        print(f"Publishing placeholder for {date_str}")
        publish_placeholder(date_str)

        # Git commit and push
        if not args.no_push:
            print("  Committing and pushing...")
            git_commit_and_push(f"daily: placeholder for {date_str} (archive gap)")
        else:
            print("  Skipping git (--no-push)")

        print(
            f"\nDone! View at: https://daliu.github.io/autotrader/daily/{date_str}.html"
        )
        return

    # --- Default mode: publish real email ---

    # Validate date
    try:
        date_obj = datetime.strptime(args.date, "%Y-%m-%d")
    except ValueError:
        print(f"ERROR: Invalid date format '{args.date}'. Use YYYY-MM-DD.")
        sys.exit(1)

    date_str = args.date

    # Validate source file
    if not os.path.exists(args.source):
        print(f"ERROR: Source file not found: {args.source}")
        sys.exit(1)

    # Freshness: detect a stale payload before it is published. Detection only —
    # a warning is printed and publishing continues, because the subscriber
    # email has already gone out by this point and a false positive must never
    # cost the day's page. --strict-freshness opts in to blocking.
    stale_warnings = check_publish_freshness(date_str, args.source)
    for warning in stale_warnings:
        print(f"{FRESHNESS_WARNING_PREFIX}: {warning}")
    if stale_warnings and args.strict_freshness:
        print("ERROR: --strict-freshness set and payload looks stale; not publishing.")
        sys.exit(3)

    # Auto-detect gaps: warn if there are missing trading days since the last entry
    if os.path.exists(INDEX_PATH):
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            index_html = f.read()
        existing = parse_existing_entries(index_html)
        if existing:
            recent_gaps = find_gaps_since_last_entry(set(existing.keys()), date_str)
            if recent_gaps:
                print(
                    f"Warning: Missing entries for: {', '.join(recent_gaps)}. "
                    f"Run with --backfill-gaps to fill them."
                )

    if not is_trading_day(date_obj):
        print(f"Warning: {date_str} is not a trading day ({date_obj.strftime('%A')}). Publishing anyway.")

    print(f"Publishing daily email for {date_str}")
    print(f"  Source: {args.source}")

    # Ensure emails directory exists
    os.makedirs(EMAILS_DIR, exist_ok=True)

    # 1. Copy source email
    email_dest = os.path.join(EMAILS_DIR, f"{date_str}.html")
    shutil.copy2(args.source, email_dest)
    print(f"  Copied email to {email_dest}")

    # 2. Extract description from email
    with open(email_dest, "r", encoding="utf-8") as f:
        email_html = f.read()
    description = extract_description(email_html)
    print(f"  Description: {description}")

    # 3. Generate wrapper page
    wrapper_path = os.path.join(DAILY_DIR, f"{date_str}.html")
    wrapper_html = generate_wrapper_page(date_str, date_obj)
    with open(wrapper_path, "w", encoding="utf-8") as f:
        f.write(wrapper_html)
    print(f"  Generated wrapper: {wrapper_path}")

    # 4. Update index
    update_index(date_str, description)

    # 5. Update sitemap
    update_sitemap()

    # 6. Git commit and push
    if not args.no_push:
        print("  Committing and pushing...")
        git_commit_and_push(f"daily: {date_str} market update")
    else:
        print("  Skipping git (--no-push)")

    print(
        f"\nDone! View at: https://daliu.github.io/autotrader/daily/{date_str}.html"
    )


if __name__ == "__main__":
    main()
