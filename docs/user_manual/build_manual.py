#!/usr/bin/env python3
"""
Build HTML and PDF from USER_MANUAL.md (same directory as this script).

Requires: pip install -r docs/user_manual/requirements-pdf.txt
  (markdown-it-py is already in the project root requirements.txt)

Usage (from repo root, with venv active):
  python docs/user_manual/build_manual.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
MD_PATH = HERE / "USER_MANUAL.md"
HTML_PATH = HERE / "USER_MANUAL.html"
PDF_PATH = HERE / "USER_MANUAL.pdf"

PRINT_CSS = """
@page { size: A4; margin: 18mm 16mm 22mm 16mm; }
body {
  font-family: "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.45;
  color: #1e293b;
  max-width: 100%;
}
h1 { font-size: 22pt; color: #0f172a; page-break-after: avoid; border-bottom: 2px solid #2563eb; padding-bottom: 0.25em; }
h2 { font-size: 15pt; color: #1e3a8a; margin-top: 1.4em; page-break-after: avoid; }
h3 { font-size: 12pt; color: #334155; margin-top: 1.1em; page-break-after: avoid; }
h4 { font-size: 11pt; color: #475569; margin-top: 0.9em; }
p { margin: 0.5em 0; orphans: 3; widows: 3; }
ul, ol { margin: 0.4em 0 0.6em 1.2em; }
li { margin: 0.2em 0; }
table { border-collapse: collapse; width: 100%; margin: 0.8em 0; font-size: 9.5pt; page-break-inside: avoid; }
th, td { border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; vertical-align: top; }
th { background: #f1f5f9; font-weight: 600; }
code { font-family: ui-monospace, monospace; font-size: 9.2pt; background: #f1f5f9; padding: 1px 4px; border-radius: 3px; }
pre { background: #f8fafc; border: 1px solid #e2e8f0; padding: 10px; border-radius: 6px; font-size: 8.8pt; overflow: hidden; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
img { max-width: 100%; height: auto; display: block; margin: 12px auto; page-break-inside: avoid; }
blockquote { margin: 0.6em 0; padding-left: 12px; border-left: 4px solid #94a3b8; color: #475569; font-size: 9.8pt; }
hr { border: none; border-top: 1px solid #e2e8f0; margin: 1.2em 0; }
.toc { background: #f8fafc; border: 1px solid #e2e8f0; padding: 12px 16px; border-radius: 8px; margin-bottom: 1.5em; page-break-after: avoid; }
.toc ul { list-style: none; margin: 0; padding-left: 0; }
.toc li { margin: 0.25em 0; }
.cover-meta { color: #64748b; font-size: 10pt; margin-bottom: 2em; }
"""


def md_to_html(md_text: str) -> str:
    md = MarkdownIt("default", {"html": False})
    return md.render(md_text)


def wrap_html(body: str, title: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{title}</title>
  <style>{PRINT_CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build USER_MANUAL.html and USER_MANUAL.pdf")
    parser.add_argument("--html-only", action="store_true", help="Skip PDF generation")
    args = parser.parse_args()

    if not MD_PATH.is_file():
        print(f"Missing {MD_PATH}", file=sys.stderr)
        return 1

    md_text = MD_PATH.read_text(encoding="utf-8")
    body = md_to_html(md_text)
    full = wrap_html(body, "Riverside High SIS — User Manual")
    HTML_PATH.write_text(full, encoding="utf-8")
    print(f"Wrote {HTML_PATH}")

    if args.html_only:
        return 0

    try:
        from weasyprint import HTML
    except ImportError:
        print(
            "WeasyPrint not installed. Run: pip install -r docs/user_manual/requirements-pdf.txt\n"
            f"HTML output is ready at {HTML_PATH} — you can open it and use Print → Save as PDF.",
            file=sys.stderr,
        )
        return 2

    base_url = HERE.as_uri() + "/"
    HTML(string=full, base_url=base_url).write_pdf(PDF_PATH)
    print(f"Wrote {PDF_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
