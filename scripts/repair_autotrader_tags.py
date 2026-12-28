"""Repair the exact Google tag block emitted by the AutoTrader publishers."""
from pathlib import Path

BROKEN = b"""  <script async src="https://www.googletagmanager.com/gtag/js?id=G-GR5Z815VXW"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){dataLayer.push(arguments);}
    gtag('js', new Date());
    gtag('config', 'G-GR5Z815VXW');
  </script>"""
FIXED = BROKEN.replace(b"G-GR5Z815VXW", b"GT-WK5N6S6F")


def repair(document):
    before, start, rest = document.partition(b"<head>")
    head, end, after = rest.partition(b"</head>")
    if not end or head.count(BROKEN) != 1 or b"GT-WK5N6S6F" in head:
        return document
    prefix = head.partition(BROKEN)[0]
    if prefix.rfind(b"<!--") > prefix.rfind(b"-->"):
        return document
    return before + start + head.replace(BROKEN, FIXED) + end + after


def main():
    for section in ("blog", "daily"):
        for page in Path("autotrader", section).glob("*.html"):
            if page.is_symlink() or not page.is_file():
                continue
            original = page.read_bytes()
            updated = repair(original)
            if updated != original:
                page.write_bytes(updated)
                print(f"Repaired Google tag in {page}")


if __name__ == "__main__":
    main()
