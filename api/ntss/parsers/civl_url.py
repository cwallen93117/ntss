"""
Parse a competition results page on civlcomps.org into the canonical
Submission.payload shape, plus best-effort metadata.

Example input URLs:
  https://civlcomps.org/event/<slug>/results/<hash>
  https://civlcomps.org/competitions/<id>/...

The page is rendered server-side, no JS required. The results live in a
plain `<table class="fs_res">` (FS scoring software output) with columns:
  # | Id | Name | Nat | Glider | Sponsor | T1..Tn | Total
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

import requests
from lxml import html as lxml_html


USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 NTSS-fetch/1.0'
)

ALLOWED_HOSTS = {'civlcomps.org', 'www.civlcomps.org'}


class CivlFetchError(ValueError):
    pass


@dataclass
class CivlParseResult:
    title: str
    civl_id: Optional[str]
    foreign_comp: Optional[bool]
    first_day: Optional[str]
    last_day: Optional[str]
    winner_score: int
    sum_task_win: int
    num_tasks: int
    results: list[dict]
    raw_url: str

    def to_payload(self) -> dict:
        """Shape matching `Submission.payload`."""
        return {'results': self.results}


def _split_name(full: str) -> tuple[str, str]:
    """'Jonny Durand' -> ('Jonny', 'Durand'). 'Mary Ann Smith' -> ('Mary Ann', 'Smith')."""
    parts = (full or '').strip().split()
    if not parts:
        return ('', '')
    if len(parts) == 1:
        return ('', parts[0])
    return (' '.join(parts[:-1]), parts[-1])


def _to_int(s: str | None) -> int:
    if not s:
        return 0
    cleaned = re.sub(r'[^\d.\-]', '', s)
    if not cleaned:
        return 0
    try:
        return int(round(float(cleaned)))
    except ValueError:
        return 0


def _to_float(s: str | None) -> float:
    if not s:
        return 0.0
    cleaned = re.sub(r'[^\d.\-]', '', s)
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def fetch_civl(url: str, *, timeout: int = 20) -> CivlParseResult:
    """
    Fetch and parse a CIVL competition results URL. Network IO + parsing.
    Raises CivlFetchError on any unrecoverable failure.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https'):
        raise CivlFetchError('URL must be http(s)://')
    if parsed.hostname not in ALLOWED_HOSTS:
        raise CivlFetchError(
            f'Only civlcomps.org URLs are allowed (got {parsed.hostname!r}).'
        )

    try:
        resp = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=timeout)
    except requests.RequestException as e:
        raise CivlFetchError(f'Could not fetch URL: {e}') from e

    if resp.status_code != 200:
        raise CivlFetchError(f'CIVL returned HTTP {resp.status_code}')

    return _parse_civl_html(resp.text, url)


def _parse_civl_html(text: str, raw_url: str) -> CivlParseResult:
    tree = lxml_html.fromstring(text)

    # Title — prefer <h1>, fall back to <title>
    h1 = tree.cssselect('h1')
    title = (h1[0].text_content() or '').strip() if h1 else ''
    if not title:
        title_el = tree.cssselect('title')
        title = (title_el[0].text_content() or '').split('|')[0].strip() if title_el else ''
    title = re.sub(r'\s+', ' ', title)

    # CIVL ID — extracted from URL path (last path segment after /results/)
    civl_id = None
    parts = [p for p in urlparse(raw_url).path.split('/') if p]
    if 'results' in parts:
        i = parts.index('results')
        if i + 1 < len(parts):
            civl_id = parts[i + 1]

    # Dates / location: CIVL pages often render these in a metadata block;
    # the layout varies by event template. Look for a date range string in the
    # form "DD Month YYYY – DD Month YYYY" anywhere in the page text.
    page_text = tree.text_content()
    first_day = last_day = None
    date_range = re.search(
        r'(\d{1,2}\s+\w+\s+\d{4})\s*[-–— ]+\s*(\d{1,2}\s+\w+\s+\d{4})',
        page_text,
    )
    if date_range:
        from datetime import datetime
        for fmt in ('%d %B %Y', '%d %b %Y'):
            try:
                first_day = datetime.strptime(date_range.group(1), fmt).date().isoformat()
                last_day = datetime.strptime(date_range.group(2), fmt).date().isoformat()
                break
            except ValueError:
                continue

    # Foreign flag — heuristic: if the page text mentions "USA" or
    # "United States" in the location header, we mark domestic. CIVL events
    # typically render country in a meta block. Defer decision to organizer
    # if uncertain — leave as None.
    foreign_comp = None
    if re.search(r'\b(USA|United States|United States of America)\b', page_text):
        foreign_comp = False

    # Results table — `<table class="fs_res">`
    tables = tree.cssselect('table.fs_res')
    if not tables:
        raise CivlFetchError(
            "Couldn't find a results table on the page. The page may be a "
            "summary index — try the per-task or 'Overall' results URL."
        )
    table = tables[0]

    # Headers — find which columns are tasks (T1, T2, …) vs structural
    headers_raw = [
        re.sub(r'\s+', ' ', (th.text_content() or '').strip())
        for th in table.cssselect('thead th, tr:first-child th')
    ]
    if not headers_raw:
        # Some tables have <th> directly inside <tbody> first row
        first_row_ths = table.cssselect('tr')[0].cssselect('th')
        headers_raw = [
            re.sub(r'\s+', ' ', (th.text_content() or '').strip())
            for th in first_row_ths
        ]

    task_cols = [i for i, h in enumerate(headers_raw) if re.fullmatch(r'T\d+', h)]
    name_col_idx = next((i for i, h in enumerate(headers_raw) if h.lower() == 'name'), 2)
    id_col_idx = next((i for i, h in enumerate(headers_raw) if h.lower() == 'id'), 1)
    pos_col_idx = next((i for i, h in enumerate(headers_raw) if h in ('#', 'Pos', 'Position')), 0)
    total_col_idx = next((i for i, h in enumerate(headers_raw) if h.lower() == 'total'),
                         len(headers_raw) - 1)

    # Body rows — skip any header row
    rows = []
    body_rows = table.cssselect('tbody tr') or table.cssselect('tr')
    task_winners: list[float] = [0.0] * len(task_cols)
    overall_winner = 0.0

    for tr in body_rows:
        tds = tr.cssselect('td')
        if not tds:
            continue
        if len(tds) < max(name_col_idx, total_col_idx) + 1:
            continue
        try:
            position = int(re.sub(r'\D', '', tds[pos_col_idx].text_content() or '') or '0')
        except (ValueError, IndexError):
            continue
        if position <= 0:
            continue

        full_name = re.sub(r'\s+', ' ', (tds[name_col_idx].text_content() or '').strip())
        first_name, last_name = _split_name(full_name)
        civl_pilot_id = re.sub(r'\D', '', tds[id_col_idx].text_content() or '')
        score = _to_int(tds[total_col_idx].text_content())

        rec: dict = {
            'position': position,
            'first_name': first_name,
            'last_name': last_name,
            'score': score,
        }
        if civl_pilot_id:
            rec['civl_id'] = int(civl_pilot_id)
        rows.append(rec)

        # Track winner scores per task and overall
        if score > overall_winner:
            overall_winner = float(score)
        for ti, col_idx in enumerate(task_cols):
            try:
                task_score = _to_float(tds[col_idx].text_content())
            except IndexError:
                continue
            if task_score > task_winners[ti]:
                task_winners[ti] = task_score

    if not rows:
        raise CivlFetchError(
            "Found a results table but couldn't extract any pilot rows. "
            "The page format may have changed."
        )

    return CivlParseResult(
        title=title or 'Untitled CIVL competition',
        civl_id=civl_id,
        foreign_comp=foreign_comp,
        first_day=first_day,
        last_day=last_day,
        winner_score=int(round(overall_winner)),
        sum_task_win=int(round(sum(task_winners))),
        num_tasks=len(task_cols),
        results=rows,
        raw_url=raw_url,
    )
