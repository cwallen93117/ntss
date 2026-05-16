"""
NTSS ranking engine — pure-Python port of legacy PHP `recalc.php` and helpers.

The functions here are pure (no I/O, no ORM) so they can be unit-tested in
isolation and reused by the orchestrator (ranking/services.py) and any
future batch / what-if tooling.

References (line numbers in the legacy source):
  - recalc.php:137-219     pilot best-4-of-N selection
  - recalc.php:269-350     competition brought-points & contributor list
  - recalc.php:411-415     available points (task validity)
  - recalc.php:418-426     per-result awarded points  *(see BUG note below)*
  - utilities.php:134-176  rank -> brought-points bracket tables
  - constants.php          per-class config (HGCLASS, MINPTS, MINSCORE, WINBONUS)

LEGACY BUG: recalc.php:418-440 iterates `$usParticipants as $usParticipant`,
but the loop body references `$participant` — a stale variable left over
from the foreign-participants foreach above. As a result, the UPDATE
statement at line 428-429 binds the *last US participant's* score/position/id
into every iteration, so the WHERE clause matches at most one row. Most
rows in the `results` table therefore retain whatever ntssPts they had at
initial entry; only one row per recalc cycle gets refreshed. This Python
port implements the *intended* algorithm.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from dateutil.relativedelta import relativedelta


# ---------------------------------------------------------------------------
# Per-class configuration (constants.php)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClassConfig:
    hgclass: int
    title: str
    min_pts: int       # MINPTS — domestic-comp brought-points floor
    min_score: int     # MINSCORE — task-validity threshold
    win_bonus_pct: int # WINBONUS — % bonus for the comp winner (0 for PG)


HG_FLEX     = ClassConfig(hgclass=1, title='Class 1 (Flex)',       min_pts=300, min_score=3600, win_bonus_pct=10)
PARAGLIDING = ClassConfig(hgclass=3, title='Class 3 (Paragliding)',min_pts=300, min_score=2700, win_bonus_pct=0)
HG_RIGID    = ClassConfig(hgclass=5, title='Class 5 (Rigid)',      min_pts=300, min_score=3600, win_bonus_pct=10)

CLASSES: dict[int, ClassConfig] = {1: HG_FLEX, 3: PARAGLIDING, 5: HG_RIGID}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def php_round(x: float) -> int:
    """PHP round(): half away from zero. Python round() uses banker's rounding."""
    if x >= 0:
        return int(x + 0.5)
    return -int(-x + 0.5)


def php_intval(x: float) -> int:
    """PHP intval(): truncate toward zero. Equivalent to int() for in-range floats."""
    return int(x)  # Python int() truncates toward zero


# ---------------------------------------------------------------------------
# Bracket tables (utilities.php)
# ---------------------------------------------------------------------------

def us_pos_to_points(rank: int) -> int:
    """utilities.php:usPos2Points(). NTSS rank -> quality points the pilot 'brings'."""
    if rank <= 15: return 45
    if rank <= 30: return 30
    if rank <= 45: return 20
    if rank <= 60: return 15
    if rank <= 75: return 10
    if rank <= 80: return 5
    return 0


def fai_pos_to_points(rank: int, hgclass: int) -> int:
    """utilities.php:faiPos2Points(). FAI WPRS rank -> brought points. Brackets differ by class."""
    if hgclass == 3:  # Paragliding (much deeper field)
        if rank <=  200: return 45
        if rank <=  400: return 30
        if rank <=  600: return 20
        if rank <=  800: return 15
        if rank <= 1000: return 10
        if rank <= 1200: return 5
        return 0
    # Hang gliding (classes 1 and 5)
    if rank <= 100: return 45
    if rank <= 200: return 30
    if rank <= 300: return 20
    if rank <= 400: return 15
    if rank <= 500: return 10
    if rank <= 600: return 5
    return 0


# ---------------------------------------------------------------------------
# Best-4-of-N selection (recalc.php:137-219)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CompResult:
    """One pilot's NTSS-pts result in a single competition (input to selection)."""
    competition_id: int
    last_day: date
    foreign: bool
    ntss_pts: int


@dataclass
class Selection:
    total_points: int
    # Up to 4 entries, padded with (0, 0). Order matches the legacy comp1..comp4 slots
    # (ie. descending NTSS pts, with tie-breaks by selection order).
    comps: list[tuple[int, int]] = field(default_factory=list)


def first_of_month(d: date) -> date:
    return d.replace(day=1)


def select_best_four(
    pilot_results: Iterable[CompResult],
    ranking_date: date,
) -> Selection:
    """
    Pick the 4 best results for a pilot under the rolling-window rules.

    `ranking_date` should be the first-of-month for the month being computed.
    The window is [ranking_date - 36 months, ranking_date).

    Devaluation: results in the 24-36 month band are multiplied by 0.85 with
    PHP-style truncation (recalc.php:172).

    Caps:
      - At most 4 selected total (recalc.php:191).
      - At most 2 foreign (recalc.php:193).
      - At most 1 from period 3, the 24-36mo band (recalc.php:195).
      - At most 2 from periods 2+3, the 12-36mo band (recalc.php:196).
    """
    rd = first_of_month(ranking_date)
    back12 = rd - relativedelta(months=12)
    back24 = rd - relativedelta(months=24)
    back36 = rd - relativedelta(months=36)

    # Filter to window, devalue period-3 results
    in_window: list[tuple[int, CompResult]] = []
    for r in pilot_results:
        if r.last_day < back36 or r.last_day >= rd:
            continue
        pts = r.ntss_pts
        if r.last_day < back24:
            pts = php_intval(pts * 0.85)
        in_window.append((pts, r))

    # Sort descending by adjusted points (stable; PHP usort is unstable, but on ties
    # the order doesn't change the SUM, only which comp_id ends up in slot 1 vs 2.
    # If you need byte-equal ordering with legacy on ties, switch to an unstable
    # sort and replicate insertion order — but that depends on DB row order, which
    # was never deterministic anyway.)
    in_window.sort(key=lambda t: -t[0])

    selected: list[tuple[int, int]] = []
    sel_p3 = sel_p2 = sel_frn = 0
    total = 0

    for pts, r in in_window:
        if len(selected) == 4:
            break
        # Period
        if   r.last_day < back24: period = 3
        elif r.last_day < back12: period = 2
        else:                     period = 1
        # Caps
        if r.foreign and sel_frn >= 2:                       continue
        if period == 3 and sel_p3 >= 1:                      continue
        if period in (2, 3) and (sel_p2 + sel_p3) >= 2:      continue
        # Accept
        selected.append((r.competition_id, pts))
        total += pts
        if r.foreign:    sel_frn += 1
        if period == 3:  sel_p3  += 1
        elif period == 2:sel_p2  += 1

    while len(selected) < 4:
        selected.append((0, 0))
    return Selection(total_points=total, comps=selected)


# ---------------------------------------------------------------------------
# Pilot ranking with tie-aware ranks (recalc.php:222-237)
# ---------------------------------------------------------------------------

@dataclass
class PilotTotal:
    pilot_id: int
    total_points: int
    selection: Selection


@dataclass
class PilotRanking(PilotTotal):
    rank: int = 0
    brought_pts: int = 0


def assign_ranks_and_brought(totals: list[PilotTotal]) -> list[PilotRanking]:
    """
    Sort pilots by total_points desc and assign tie-aware ranks. Returns a new list.

    Tie semantics (recalc.php:225-232): tied pilots share the higher rank, but
    the post-tie pilot resumes at i+1 — i.e. *standard competition ranking*
    with gaps after ties (1, 1, 1, 4), not dense ranking (1, 1, 1, 2). The
    PHP code achieves this by running `$rank++` every iteration and then
    only OVERRIDING the rank for tied pilots, leaving `$rank` advanced.

    Brought points come from the bracket table.
    """
    sorted_totals = sorted(totals, key=lambda p: -p.total_points)
    out: list[PilotRanking] = []
    for i, p in enumerate(sorted_totals):
        if i > 0 and p.total_points == sorted_totals[i-1].total_points:
            rank = out[-1].rank  # tied: share previous pilot's rank
        else:
            rank = i + 1          # gap-after-tie: jump to natural position
        out.append(PilotRanking(
            pilot_id=p.pilot_id,
            total_points=p.total_points,
            selection=p.selection,
            rank=rank,
            brought_pts=us_pos_to_points(rank),
        ))
    return out


# ---------------------------------------------------------------------------
# Competition brought-points + contributor list (recalc.php:269-350)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ForeignContributor:
    civl_id: int
    civl_name: str
    points: int  # from FAI WPRS rank -> bracket lookup, set at participants entry time


@dataclass(frozen=True)
class UsContributor:
    pilot_id: int
    first_name: str
    last_name: str
    points: int  # current month's brought-points from us_pos_to_points(rank)


def calculate_competition_brought_points(
    foreign: list[ForeignContributor],
    us: list[UsContributor],
    is_foreign_comp: bool,
    cls: ClassConfig,
) -> tuple[int, str]:
    """
    Combine foreign + US contributors, sort desc by points (US above foreign on ties),
    sum the top 15, cap at 600. Domestic comps additionally get a MINPTS floor.

    Returns (brought_pts, ntssPilots_text). The display text is the legacy
    'top-15 contributors' string stored in competitions.ntssPilots, format:
        "<pts> : <name>\\n<pts> : <name>\\n..."
    where US names are wrapped in <b>...</b>.
    """
    # Tag each contributor with is_us flag for tie-breaking
    rows: list[tuple[int, bool, str]] = []
    rows.extend((c.points, False, c.civl_name) for c in foreign)
    rows.extend((c.points, True,  f"<b>{c.first_name} {c.last_name}</b>") for c in us)

    # Sort desc by points; on ties, US (True) above foreign (False). `not is_us`
    # gives False(0) for US which sorts first under ascending order.
    rows.sort(key=lambda r: (-r[0], (not r[1])))

    top = rows[:15]
    pts_brought = min(600, sum(r[0] for r in top))
    if not is_foreign_comp:
        pts_brought = max(pts_brought, cls.min_pts)

    ntss_pilots_text = "\n".join(f"{r[0]} : {r[2]}" for r in top)
    return pts_brought, ntss_pilots_text


def calculate_available_points(
    brought_pts: int,
    sum_task_win: int,
    winner_score: int,
    cls: ClassConfig,
) -> int:
    """
    recalc.php:411-415. The pool of NTSS points the comp can distribute,
    devalued by task validity. PHP uses round() on a float result — we match
    that semantically (Python round() rounds half-to-even; we use php_round).

    If sumTaskWin yields zero pool (older comps without recorded task winners),
    fall back to using the winner's score — recalc.php:413-414.
    """
    avail = php_round(brought_pts * min(sum_task_win / cls.min_score, 1.0))
    if avail == 0:
        avail = php_round(brought_pts * min(winner_score / cls.min_score, 1.0))
    return avail


def calculate_awarded_points(
    avail_pts: int,
    pilot_score: int,
    pilot_position: int,
    winner_score: int,
    cls: ClassConfig,
) -> int:
    """
    Per-pilot NTSS points awarded for one result.

    Linear scaling: `avail * pilot_score / winner_score`, plus an optional
    winner bonus for position 1 (recalc.php:422-423). Truncated to int after
    rounding (PHP `intval(round(x))`).

    LEGACY BUG (see module docstring): the PHP source uses the wrong loop
    variable here, so this is the *intended* algorithm. Per-pilot scaling is
    correct mathematically.
    """
    if winner_score == 0:
        return 0
    pts = avail_pts * pilot_score / winner_score
    if pilot_position == 1 and cls.win_bonus_pct:
        pts *= 1 + cls.win_bonus_pct / 100.0
    return int(php_round(pts))  # PHP intval(round(...))
