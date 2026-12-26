#!/usr/bin/env python3
"""
Title: newdiary.py
Description:
  Write the standard template for a diary file.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


def pivot_year(two_digit_year: int) -> int:
    """Mirror the original Perl pivot: 00-29 => 2000+, else 1900+."""
    if two_digit_year < 30:
        return 2000 + two_digit_year
    return 1900 + two_digit_year


def build_filename(now: datetime) -> tuple[str, str]:
    """Return (filedate, filename) using YYYYMMDD formatting."""
    month = int(now.strftime("%m"))
    day = int(now.strftime("%d"))
    year = pivot_year(int(now.strftime("%y")))
    filedate = f"{year:04d}{month:02d}{day:02d}"
    filename = f"{filedate}.html"
    return filedate, filename


def build_contents(filedate: str, filename: str) -> str:
    """Generate the HTML template text."""
    return (
        "<!--\n"
        f"Title:{filename}\n\n"
        "Maintenance History:\n  $Id$\n\n  $Log$\n"
        "-->\n\n"
        "<HTML>\n<HEAD>\n"
        f"<TITLE>{filedate}</TITLE>\n"
        "<META NAME=\"DESCRIPTION\" CONTENT=\"diary\">\n"
        f"<META NAME=\"KEYWORDS\" CONTENT=\"{filedate}\">\n"
        "</HEAD>\n<BODY>\n\n"
        "<HR>\n<A HREF=\"./index.html\">Diary Index</A>\n"
        "<PRE>$Id$</PRE>\n"
        "</BODY>\n</HTML>\n\n"
        "<!--\n"
        "#;;; Local Variables: ***\n"
        "#;;; mode:html ***\n"
        "#;;; End: ***\n"
        "-->\n"
    )


def main() -> None:
    now = datetime.now()
    filedate, filename = build_filename(now)
    output_path = Path(filename)

    if output_path.exists():
        raise SystemExit("file exists")

    output_path.write_text(build_contents(filedate, filename), encoding="ascii")


if __name__ == "__main__":
    main()
