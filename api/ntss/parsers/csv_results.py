"""
Normalize a results CSV into the canonical Submission.payload['results'] shape.

Required columns (case-insensitive, whitespace ignored):
  position, last_name, first_name, score
Optional:
  civl_id

Accepts either ',' or ';' as delimiter; auto-detects via csv.Sniffer.

Raises ValueError on missing required columns or unparseable rows.
"""
from __future__ import annotations

import csv
import io
from typing import Iterable


REQUIRED = {'position', 'last_name', 'first_name', 'score'}
ALIASES = {
    'pos': 'position', 'rank': 'position', 'place': 'position',
    'last': 'last_name', 'lastname': 'last_name', 'surname': 'last_name',
    'first': 'first_name', 'firstname': 'first_name', 'given': 'first_name',
    'civl': 'civl_id', 'civlid': 'civl_id', 'civl id': 'civl_id',
    'pts': 'score', 'points': 'score',
}


def _normalize_header(h: str) -> str:
    h = h.strip().lower().replace('-', '_').replace(' ', '_')
    return ALIASES.get(h.replace('_', ' '), ALIASES.get(h, h))


def parse_results_csv(text: str | bytes) -> list[dict]:
    if isinstance(text, bytes):
        text = text.decode('utf-8-sig', errors='replace')
    if not text.strip():
        raise ValueError('CSV is empty')

    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if reader.fieldnames is None:
        raise ValueError('CSV has no header row')

    headers = {raw: _normalize_header(raw) for raw in reader.fieldnames}
    seen = set(headers.values())
    missing = REQUIRED - seen
    if missing:
        raise ValueError(f'CSV missing required columns: {sorted(missing)}; '
                         f'got {sorted(seen)}')

    out: list[dict] = []
    for line_num, raw in enumerate(reader, start=2):  # header is row 1
        norm = {headers[k]: (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k in headers}
        try:
            position = int(norm['position'])
            score = int(float(norm['score']))  # tolerate "945.0"
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f'Row {line_num}: cannot parse position/score ({e})')
        rec = {
            'position': position,
            'last_name': norm.get('last_name', ''),
            'first_name': norm.get('first_name', ''),
            'score': score,
        }
        civl = norm.get('civl_id')
        if civl:
            try:
                rec['civl_id'] = int(civl)
            except ValueError:
                pass  # ignore malformed CIVL IDs rather than fail the whole upload
        out.append(rec)
    return out
