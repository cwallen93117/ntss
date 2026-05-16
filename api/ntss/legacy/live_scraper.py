"""
Live scraper for the production legacy NTSS site at ntss.ushpa.aero.

The live site runs the same PHP code we have a copy of in `ntss3/ntss3/`.
Three classes are deployed at:
    https://ntss.ushpa.aero/ntss1/   (Class 1 — HG flex)
    https://ntss.ushpa.aero/ntss3/   (Class 3 — Paragliding)
    https://ntss.ushpa.aero/ntss5/   (Class 5 — HG rigid)

Page layout (matches the local PHP source we have):

  index.php
    Header form with `dateYear` / `dateMonth` POST inputs.
    Output is the snapshot for that month.
    First `<table class="tab">` is the competition list (multi-year columns).
    Second `<table class="tab">` is the pilot ranking table:
      Pos | Name (pilot.php link) | Points | spacer
      | C1 pts | C1 abbrev (competition.php link)
      | C2 pts | C2 abbrev | C3 pts | C3 abbrev | C4 pts | C4 abbrev

  competition.php  (POST: id=N)
    Header with comp title + brought points + dates.
    Tables for US results and foreign participants.

  pilot.php  (POST: id=N)
    Pilot's snapshot history (rank, points, top-4 across snapshots),
    above the standard ranking table.

Detail pages use POST forms — the legacy app's `submitForm()` JS submits
hidden forms rather than putting `?id=N` in the URL. A plain `POST` works
fine for scraping.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import requests
from lxml import html as lxml_html


USER_AGENT = (
    'Mozilla/5.0 (compatible; NTSS-mirror/1.0; +https://ntss.ushpa.aero) '
    'Python-requests/2.32 lxml/5'
)
DEFAULT_BASE = 'https://ntss.ushpa.aero'

# Pull pilot-id and comp-id from `submitForm('POST', 'X.php', {'id':NN})` calls
_SUBMIT_RE = re.compile(
    r"submitForm\('(?:GET|POST)',\s*'(?P<page>competition|pilot)\.php',\s*\{'id':(?P<id>\d+)\}"
)
_TITLE_PARENS = re.compile(r'^(.*?)\s*\((\d+)\)\s*$')
_HEADER_DATE_RE = re.compile(r'(\d{4})-(\d{2})-(\d{2})\s+USHPA\s+NTSS\s+Ranking\s*-\s*Class\s+(\d)')


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class LiveComp:
    legacy_id: int
    title: str
    brought_pts: int
    is_us: bool
    year_column: int | None = None  # which header column (year) the comp came from


@dataclass
class LiveTopFour:
    comp_id: int
    pts: int
    abbrev: str


@dataclass
class LivePilotRanking:
    pilot_id: int
    rank: int
    name: str
    points: int
    top_four: list[LiveTopFour] = field(default_factory=list)


@dataclass
class LiveIndexPage:
    snapshot_date: date           # First-of-month per the legacy app
    hgclass: int
    competitions: list[LiveComp]
    rankings: list[LivePilotRanking]


@dataclass
class LiveResult:
    """A pilot's row inside competition.php?id=X output.

    The live page does NOT include pilot IDs in the results table — it just
    shows the pilot name. The orchestrator name-matches against existing
    Pilot rows from the index scrape, creating new rows when needed.
    pilot_id is set only when an anchor with submitForm() was present
    (rare on the live site).
    """
    pilot_id: Optional[int]
    pilot_name: str
    position: int
    score: int
    ntss_pts: int


@dataclass
class LiveForeignParticipant:
    civl_id: int | None
    civl_name: str
    points: int


@dataclass
class LivePilotHistoryRow:
    """One row from `pilot.php?id=N` — the pilot's appearance in a single comp."""
    comp_title: str
    comp_date: date
    period: str           # "1-12" / "13-24" / "25-36" — months-back band
    position: int
    score: int
    ntss_pts: int


@dataclass
class LiveCompetitionDetail:
    legacy_id: int
    title: str
    brought_pts: int
    first_day: Optional[date]
    last_day: Optional[date]
    sum_task_win: int
    winner_score: int
    foreign_comp: bool | None
    us_results: list[LiveResult]
    foreign_participants: list[LiveForeignParticipant]


# ---------------------------------------------------------------------------
# Scraper client
# ---------------------------------------------------------------------------

class LiveScraper:
    """A small client with connection-pooling, polite delay, and retries."""

    def __init__(self, base_url: str = DEFAULT_BASE, *,
                 delay_seconds: float = 0.6, timeout: int = 20):
        self.base = base_url.rstrip('/')
        self.delay = delay_seconds
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update({'User-Agent': USER_AGENT})
        self._last_fetch = 0.0

    def _wait(self):
        elapsed = time.monotonic() - self._last_fetch
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        self._wait()
        try:
            r = self.s.request(method, url, timeout=self.timeout, **kwargs)
        finally:
            self._last_fetch = time.monotonic()
        if r.status_code != 200:
            raise RuntimeError(f'{method} {url} -> HTTP {r.status_code}')
        return r

    # --- public fetches ---

    def fetch_index(self, hgclass: int, year: int, month: int) -> LiveIndexPage:
        url = f'{self.base}/ntss{hgclass}/index.php'
        r = self._request('POST', url, data={'dateYear': year, 'dateMonth': f'{month:02d}'})
        return parse_index(r.text, hgclass)

    def fetch_competition(self, hgclass: int, comp_id: int) -> LiveCompetitionDetail:
        url = f'{self.base}/ntss{hgclass}/competition.php'
        r = self._request('POST', url, data={'id': comp_id})
        return parse_competition(r.text, comp_id)

    def fetch_pilot_html(self, hgclass: int, pilot_id: int) -> str:
        """Pilot detail page is GET-based on the legacy site (submitForm uses GET)."""
        url = f'{self.base}/ntss{hgclass}/pilot.php'
        r = self._request('GET', url, params={'id': pilot_id})
        return r.text


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_index(text: str, hgclass: int) -> LiveIndexPage:
    tree = lxml_html.fromstring(text)

    # Snapshot date from the H2 — "<YYYY-MM-DD> USHPA NTSS Ranking - Class N"
    page_text = tree.text_content()
    m = _HEADER_DATE_RE.search(page_text)
    if m:
        snap = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    else:
        snap = date.today().replace(day=1)

    # `submitForm('POST','competition.php',{'id':NN})` — gather comps + their
    # context. We pair each onclick with the surrounding cell text to extract
    # the title + brought_pts.
    comps: dict[int, LiveComp] = {}
    rankings: list[LivePilotRanking] = []

    # Walk every `table.tab`, classify by content
    for tbl in tree.cssselect('table.tab'):
        rows = tbl.cssselect('tr')
        if not rows:
            continue
        header = ' '.join(t.text_content().strip() for t in rows[0].cssselect('th'))
        is_pilot_table = ('Pos' in header and 'Comp 1' in header)
        # Anything else with competition.php submitForm calls is a comp list table
        is_comp_table = (not is_pilot_table) and ('competition.php' in (
            ''.join(td.get('onclick', '') or '' for td in tbl.cssselect('td'))
            + ''.join(a.get('onclick', '') or '' for a in tbl.cssselect('a'))
        ))

        if is_comp_table:
            # Header text varies by snapshot type:
            #   - Static finals: "<year> <year>" columns (numeric)
            #   - Live index: "36 Months / 24 Months / 12 Months"
            # We map column index -> approximate year using snapshot date
            ths = rows[0].cssselect('th')
            col_years: list[int | None] = []
            for ci, th in enumerate(ths):
                t = (th.text_content() or '').strip()
                if t.isdigit() and len(t) == 4:
                    col_years.append(int(t))
                elif t.endswith('Months'):
                    # "12 Months" → most recent (snap year), "36 Months" → 3y back
                    months = int(re.sub(r'\D', '', t) or '12')
                    approx_year = snap.year - max(0, (months // 12) - 1)
                    col_years.append(approx_year)
                else:
                    col_years.append(None)
            for tr in rows[1:]:
                for ci, td in enumerate(tr.cssselect('td')):
                    text = (td.text_content() or '').strip()
                    if not text:
                        continue
                    sm = _SUBMIT_RE.search(td.get('onclick', '') or '')
                    if not sm or sm.group('page') != 'competition':
                        # Try anchors with onclick
                        for a in td.cssselect('a'):
                            sm = _SUBMIT_RE.search(a.get('onclick', '') or '')
                            if sm and sm.group('page') == 'competition':
                                break
                    if not sm:
                        continue
                    cid = int(sm.group('id'))
                    tm = _TITLE_PARENS.match(text)
                    title = tm.group(1).strip() if tm else text
                    brought = int(tm.group(2)) if tm else 0
                    is_us = bool(td.cssselect('b'))
                    if cid not in comps:
                        comps[cid] = LiveComp(
                            legacy_id=cid, title=title, brought_pts=brought,
                            is_us=is_us,
                            year_column=col_years[ci] if ci < len(col_years) else None,
                        )

        elif is_pilot_table:
            for tr in rows[1:]:
                tds = tr.cssselect('td')
                if len(tds) < 4:
                    continue
                rank_txt = (tds[0].text_content() or '').strip()
                if not rank_txt.isdigit():
                    continue
                rank = int(rank_txt)
                # Pilot ID + name from the second cell
                anchor = tds[1].cssselect('a')
                if not anchor:
                    continue
                pm = _SUBMIT_RE.search(anchor[0].get('onclick', '') or '')
                if not pm or pm.group('page') != 'pilot':
                    continue
                pid = int(pm.group('id'))
                name = (anchor[0].text_content() or '').strip()
                points = int(re.sub(r'\D', '', tds[2].text_content() or '0') or 0)

                top4: list[LiveTopFour] = []
                for slot in range(4):
                    pts_idx, abbr_idx = 4 + slot * 2, 5 + slot * 2
                    if abbr_idx >= len(tds):
                        break
                    pts_a = tds[pts_idx].cssselect('a')
                    abbr_a = tds[abbr_idx].cssselect('a')
                    if not pts_a or not abbr_a:
                        continue
                    cmatch = _SUBMIT_RE.search(abbr_a[0].get('onclick', '') or '')
                    if not cmatch or cmatch.group('page') != 'competition':
                        continue
                    pts_text = (pts_a[0].text_content() or '').strip().replace('\xa0', '')
                    if not pts_text:
                        continue
                    try:
                        pts_val = int(pts_text)
                    except ValueError:
                        continue
                    abbr = (abbr_a[0].text_content() or '').strip(' ()')
                    top4.append(LiveTopFour(
                        comp_id=int(cmatch.group('id')),
                        pts=pts_val, abbrev=abbr,
                    ))
                rankings.append(LivePilotRanking(
                    pilot_id=pid, rank=rank, name=name, points=points,
                    top_four=top4,
                ))

    return LiveIndexPage(
        snapshot_date=snap, hgclass=hgclass,
        competitions=list(comps.values()), rankings=rankings,
    )


_PILOTS_NTSS_RE = re.compile(r'(\d+)\s*:\s*([^\d]{2,}?)(?=\d+\s*:|$)', re.S)


def _parse_us_date(s: str) -> Optional[date]:
    """Parse 'MM/DD/YYYY' or 'YYYY-MM-DD'. Returns None on failure."""
    s = s.strip()
    from datetime import datetime
    for fmt in ('%m/%d/%Y', '%Y-%m-%d', '%d %B %Y', '%d %b %Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _first_int(s: str) -> int:
    """'600 (100% valid)' -> 600. '4237' -> 4237. '' -> 0."""
    m = re.search(r'-?\d+', s or '')
    return int(m.group(0)) if m else 0


def parse_pilot_history(text: str) -> list[LivePilotHistoryRow]:
    """
    Parse `pilot.php?id=N` output. The relevant table has headers:
        Competition | Date | Period | Pos | Score | NTSS Points
    One data row per comp in the pilot's 36-month rolling window.
    """
    tree = lxml_html.fromstring(text)
    out: list[LivePilotHistoryRow] = []
    for tbl in tree.cssselect('table.tab'):
        rows = tbl.cssselect('tr')
        if not rows:
            continue
        headers = [(th.text_content() or '').strip().lower() for th in rows[0].cssselect('th')]
        joined = ' '.join(headers)
        if not ('competition' in joined and 'date' in joined and 'pos' in joined):
            continue
        try:
            i_comp = headers.index('competition')
            i_date = headers.index('date')
            i_period = headers.index('period') if 'period' in headers else 2
            i_pos = headers.index('pos')
            i_score = headers.index('score') if 'score' in headers else 4
            i_pts = next(i for i, h in enumerate(headers) if 'ntss' in h or 'points' in h)
        except (ValueError, StopIteration):
            continue

        from datetime import datetime
        for tr in rows[1:]:
            tds = tr.cssselect('td')
            if len(tds) <= max(i_comp, i_date, i_pos, i_score, i_pts):
                continue
            comp_title = (tds[i_comp].text_content() or '').strip()
            date_txt = (tds[i_date].text_content() or '').strip()
            try:
                comp_date = datetime.strptime(date_txt, '%Y-%m-%d').date()
            except ValueError:
                try:
                    comp_date = datetime.strptime(date_txt, '%m/%d/%Y').date()
                except ValueError:
                    continue
            pos_t = (tds[i_pos].text_content() or '').strip()
            if not pos_t.isdigit():
                continue
            out.append(LivePilotHistoryRow(
                comp_title=comp_title,
                comp_date=comp_date,
                period=(tds[i_period].text_content() or '').strip(),
                position=int(pos_t),
                score=int(re.sub(r'\D', '', tds[i_score].text_content() or '0') or 0),
                ntss_pts=int(re.sub(r'\D', '', tds[i_pts].text_content() or '0') or 0),
            ))
        return out
    return out


def parse_competition(text: str, comp_id: int) -> LiveCompetitionDetail:
    """
    The live `competition.php?id=N` page has two `<table class="tab">`:
      * Table 0 — metadata as key/value rows (2 cells per row).
        Keys observed: First task date, Last task date, Foreign, Points
        brought, Sum of task winners points, Winners score, Overall
        validity, Pilots bringing NTSS points, Notes.
      * Table 1 — US per-pilot results: Pos | Name | Score | Points.
    No headers in table 0; table 1 has `<th>` rows.

    Foreign participants come back as a single concatenated string in the
    "Pilots bringing NTSS points" cell (e.g. "45 : Meryl Delferriere45 : ...").
    We split that into ForeignParticipant rows for the contributors that
    aren't already in `us_results`.
    """
    tree = lxml_html.fromstring(text)

    # Title from h2: "Competition Results : <Title>(<Abbrev>)"
    h2 = tree.cssselect('h2')
    raw_title = (h2[0].text_content() or '').strip() if h2 else ''
    title = re.sub(r'^\s*Competition\s+Results\s*:\s*', '', raw_title)
    title = re.sub(r'\s*\([^)]+\)\s*$', '', title).strip()

    tables = tree.cssselect('table.tab')
    meta: dict[str, str] = {}
    if tables:
        for tr in tables[0].cssselect('tr'):
            cells = [td.text_content().strip() for td in tr.cssselect('td')]
            if len(cells) >= 2 and cells[0]:
                meta[cells[0].lower()] = cells[1]

    first_day = _parse_us_date(meta.get('first task date', ''))
    last_day = _parse_us_date(meta.get('last task date', ''))
    brought_pts = _first_int(meta.get('points brought', ''))
    winner_score = _first_int(meta.get('winners score', meta.get("winner's score", '')))
    sum_task_win = _first_int(meta.get('sum of task winners points', ''))
    foreign_str = meta.get('foreign', '').strip().lower()
    foreign_comp = True if foreign_str.startswith('y') else False if foreign_str.startswith('n') else None

    # US per-pilot results — table 1 typically
    us_results: list[LiveResult] = []
    for tbl in tables[1:]:
        rows = tbl.cssselect('tr')
        if not rows:
            continue
        headers = [(th.text_content() or '').strip().lower() for th in rows[0].cssselect('th')]
        joined = ' '.join(headers)
        looks_like_results = (
            'pos' in joined and ('name' in joined or 'pilot' in joined)
            and ('score' in joined or 'points' in joined)
        )
        if not looks_like_results:
            continue
        # Map header → column index
        idx_pos = next((i for i, h in enumerate(headers) if h == 'pos'), 0)
        idx_name = next((i for i, h in enumerate(headers) if h in ('name', 'pilot')), 1)
        idx_score = next((i for i, h in enumerate(headers) if h == 'score'), 2)
        idx_pts = next((i for i, h in enumerate(headers) if h in ('points', 'ntss', 'ntss pts', 'ntsspts')), 3)

        for tr in rows[1:]:
            tds = tr.cssselect('td')
            if len(tds) <= max(idx_pos, idx_name, idx_score, idx_pts):
                continue
            pos_t = (tds[idx_pos].text_content() or '').strip()
            if not pos_t.isdigit():
                continue
            pilot_id: Optional[int] = None
            anchor = tds[idx_name].cssselect('a')
            if anchor:
                pm = _SUBMIT_RE.search(anchor[0].get('onclick', '') or '')
                if pm and pm.group('page') == 'pilot':
                    pilot_id = int(pm.group('id'))
                pname = (anchor[0].text_content() or '').strip()
            else:
                pname = (tds[idx_name].text_content() or '').strip()
            # Strip the trailing female-symbol marker the legacy app adds for
            # women's-comp pilots ("Alexia Fischer ♀")
            pname = re.sub(r'\s*[♀♂]\s*$', '', pname).replace('\xa0', ' ').strip()
            if not pname:
                continue
            us_results.append(LiveResult(
                pilot_id=pilot_id, pilot_name=pname,
                position=int(pos_t),
                score=_first_int(tds[idx_score].text_content()),
                ntss_pts=_first_int(tds[idx_pts].text_content()),
            ))

    # Foreign contributors are smushed into a single cell as "PTS : Name PTS : Name ..."
    foreign: list[LiveForeignParticipant] = []
    raw_contribs = meta.get('pilots bringing ntss points', '')
    if raw_contribs:
        us_names = {r.pilot_name.lower() for r in us_results}
        for m in _PILOTS_NTSS_RE.finditer(raw_contribs):
            pts_val = int(m.group(1))
            name = m.group(2).strip().rstrip(',').strip()
            if not name:
                continue
            if name.lower() in us_names:
                continue
            foreign.append(LiveForeignParticipant(
                civl_id=None, civl_name=name, points=pts_val,
            ))

    return LiveCompetitionDetail(
        legacy_id=comp_id, title=title or f'Competition {comp_id}',
        brought_pts=brought_pts, first_day=first_day, last_day=last_day,
        sum_task_win=sum_task_win, winner_score=winner_score,
        foreign_comp=foreign_comp,
        us_results=us_results, foreign_participants=foreign,
    )
