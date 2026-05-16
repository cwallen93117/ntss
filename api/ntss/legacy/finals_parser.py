"""
Parser for the legacy yearly _finals.html files (2009-2014, 6 files).

These are hand-coded XHTML snapshots of the year-end paragliding ranking
published on the old NTSS site. They give us partial historical data
without needing the legacy MySQL DB:
  - Competition list with brought-points and US/foreign flag
  - Pilot list (with legacy IDs preserved)
  - Pilot ranking (rank, total points, top-4 contributing comps)

Limitations: per-competition per-pilot results (results.score, position)
are NOT in these files — they're in the DB only. So we can SEED the public
site with finals views, but we can't re-run the engine end-to-end without
losing the original score data.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from lxml import html as lxml_html


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ParsedComp:
    legacy_id: int
    title: str
    brought_pts: int
    is_us: bool       # True if wrapped in <b> in the comp list
    year: int | None  # Inferred from the column header it appeared in


@dataclass
class ParsedTopFour:
    comp_id: int
    pts: int
    abbrev: str       # "RRN2012" — short comp tag


@dataclass
class ParsedPilotRanking:
    pilot_id: int
    rank: int
    name: str
    total_pts: int
    top_four: list[ParsedTopFour] = field(default_factory=list)


@dataclass
class ParsedFinals:
    year: int
    competitions: list[ParsedComp]
    rankings: list[ParsedPilotRanking]


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

_COMP_HREF = re.compile(r'competition\.php\?id=(\d+)')
_PILOT_HREF = re.compile(r'pilot\.php\?id=(\d+)')
_TITLE_PARENS = re.compile(r'^(.*?)\s*\((\d+)\)\s*$')


def _extract_year_from_filename(path: Path) -> int:
    m = re.match(r'(\d{4})_finals\.html$', path.name)
    if not m:
        raise ValueError(f'Cannot extract year from {path.name}')
    return int(m.group(1))


def _parse_comp_list(tree, year_columns: list[int]) -> dict[int, ParsedComp]:
    """
    Find the competition-list table (first table.tab containing competition.php links)
    and parse each cell into a ParsedComp. Year is determined by the column header.
    """
    comps: dict[int, ParsedComp] = {}
    for tbl in tree.cssselect('table.tab'):
        rows = tbl.cssselect('tr')
        if not rows:
            continue
        header = rows[0]
        ths = header.cssselect('th')
        # Comp-list table: all <th>s are year numbers
        try:
            col_years = [int((th.text_content() or '').strip()) for th in ths]
        except ValueError:
            continue  # Not the comp-list table

        for tr in rows[1:]:
            for ci, td in enumerate(tr.cssselect('td')):
                a = td.cssselect('a')
                if not a:
                    continue
                href = a[0].get('href', '')
                m = _COMP_HREF.search(href)
                if not m:
                    continue
                lid = int(m.group(1))
                text = (a[0].text_content() or '').strip()
                tm = _TITLE_PARENS.match(text)
                if tm:
                    title, brought = tm.group(1).strip(), int(tm.group(2))
                else:
                    title, brought = text, 0
                # Bold = US comp
                is_us = bool(td.cssselect('b'))
                if lid not in comps:  # First occurrence wins
                    comps[lid] = ParsedComp(
                        legacy_id=lid, title=title, brought_pts=brought,
                        is_us=is_us, year=col_years[ci] if ci < len(col_years) else None,
                    )
        return comps  # First matching table is THE comp list
    return comps


def _parse_pilot_table(tree) -> list[ParsedPilotRanking]:
    """
    Pilot-ranking table: header has 'Pos', 'Name', 'Points', and the body
    has rows with 12 cells each. Cell layout (per legacy 2014_finals.html):
        0=rank, 1=name(<a href="pilot.php?id=N">), 2=total_points,
        3=spacer, 4=c1pts, 5=c1abbrev(<a href=competition.php?id=...>),
        6=c2pts, 7=c2abbrev, 8=c3pts, 9=c3abbrev, 10=c4pts, 11=c4abbrev
    """
    out: list[ParsedPilotRanking] = []
    for tbl in tree.cssselect('table.tab'):
        rows = tbl.cssselect('tr')
        if not rows:
            continue
        header = rows[0].text_content().lower()
        if 'pos' not in header or 'points' not in header or 'comp 1' not in header:
            continue
        for tr in rows[1:]:
            tds = tr.cssselect('td')
            if len(tds) < 4:
                continue
            try:
                rank = int(tds[0].text_content().strip())
            except (ValueError, IndexError):
                continue
            a = tds[1].cssselect('a')
            if not a:
                continue
            m = _PILOT_HREF.search(a[0].get('href', ''))
            if not m:
                continue
            pilot_id = int(m.group(1))
            name = (a[0].text_content() or '').strip()
            total = int((tds[2].text_content() or '0').replace('\xa0', '').strip() or 0)

            top_four: list[ParsedTopFour] = []
            for slot in range(4):
                pts_idx, abbr_idx = 4 + slot * 2, 5 + slot * 2
                if abbr_idx >= len(tds):
                    break
                pts_a = tds[pts_idx].cssselect('a')
                abbr_a = tds[abbr_idx].cssselect('a')
                if not pts_a or not abbr_a:
                    continue
                pts_text = (pts_a[0].text_content() or '').replace('\xa0', '').strip()
                if not pts_text:
                    continue
                try:
                    pts = int(pts_text)
                except ValueError:
                    continue
                cm = _COMP_HREF.search(abbr_a[0].get('href', ''))
                if not cm:
                    continue
                abbrev = (abbr_a[0].text_content() or '').strip(' ()')
                top_four.append(ParsedTopFour(comp_id=int(cm.group(1)), pts=pts, abbrev=abbrev))
            out.append(ParsedPilotRanking(
                pilot_id=pilot_id, rank=rank, name=name, total_pts=total,
                top_four=top_four,
            ))
        return out
    return out


def parse_finals_html(path: Path) -> ParsedFinals:
    year = _extract_year_from_filename(path)
    text = path.read_bytes()
    tree = lxml_html.fromstring(text)

    comps = _parse_comp_list(tree, year_columns=[year - 2, year - 1])
    rankings = _parse_pilot_table(tree)
    return ParsedFinals(
        year=year,
        competitions=list(comps.values()),
        rankings=rankings,
    )
