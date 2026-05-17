import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Competition, Paginated, RankingsResponse } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';
import { formatDate } from '../lib/format';

function podiumClass(rank: number) {
  if (rank === 1) return 'is-podium-1';
  if (rank === 2) return 'is-podium-2';
  if (rank === 3) return 'is-podium-3';
  return '';
}

function CompCell({ slot, lastDayByComp }: {
  slot?: RankingsResponse['rankings'][number]['top_four'][number];
  lastDayByComp: Map<number, string>;
}) {
  if (!slot) {
    return (
      <>
        <td className="comp-pts">—</td>
        <td className="comp-ttl"></td>
      </>
    );
  }
  const color = slot.foreign_comp ? 'var(--cyan)' : 'var(--magenta)';
  const last = lastDayByComp.get(slot.comp_id);
  const label = last ? shortTitle(slot.title, last) : slot.title;
  return (
    <>
      <td className="comp-pts">{slot.pts}</td>
      <td className="comp-ttl">
        <Link to={`/comp/${slot.comp_id}`}
              title={slot.title}
              style={{ color, textDecoration: 'none' }}>
          {label}
        </Link>
      </td>
    </>
  );
}

function subMonthsUTC(d: Date, months: number) {
  const r = new Date(d);
  r.setUTCMonth(r.getUTCMonth() - months);
  return r;
}

const SHORT_STOP = new Set([
  'the', 'of', 'at', 'in', 'on', 'and', 'for', 'to', '&',
  'de', 'la', 'du', 'le', 'des', 'el',
]);

function shortTitle(title: string, lastDay?: string): string {
  const yr = lastDay ? lastDay.slice(2, 4) : '';
  const letters: string[] = [];
  for (const raw of title.split(/[\s\-—,'']+/)) {
    if (!raw) continue;
    const tok = raw.toLowerCase();
    if (SHORT_STOP.has(tok)) continue;
    if (/^\d+(?:th|st|nd|rd)?$/.test(tok)) continue;
    if (letters.length >= 4) break;
    letters.push(raw[0].toUpperCase());
  }
  return letters.join('') + yr;
}

function CompBucketCell({ comp }: { comp?: Competition }) {
  if (!comp) return <td></td>;
  const isUS = !comp.foreign_comp;
  return (
    <td>
      <Link
        to={`/comp/${comp.id}`}
        style={{
          color: isUS ? 'var(--magenta)' : 'var(--cyan)',
          fontWeight: 400,
          textDecoration: 'none',
        }}
      >
        {comp.title}{' '}
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)' }}>
          · {shortTitle(comp.title, comp.last_day)} · {comp.brought_pts}
        </span>
      </Link>
    </td>
  );
}

export function Home() {
  const { hgclass } = useGliderClass();
  const [compsOpen, setCompsOpen] = useState(true);
  const [data, setData] = useState<RankingsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [date, setDate] = useState<string | undefined>(undefined);

  useEffect(() => {
    setData(null);
    setError(null);
    api.rankings(hgclass, date).then(setData).catch((e) => setError(String(e)));
  }, [hgclass, date]);

  // When class changes, drop a stale date selection so we re-default to latest
  useEffect(() => { setDate(undefined); }, [hgclass]);

  const filtered = data?.rankings ?? [];

  const [comps, setComps] = useState<Competition[] | null>(null);

  useEffect(() => {
    if (!data?.rank_date) { setComps(null); return; }
    let cancelled = false;
    api.competitionsList(hgclass).then((res) => {
      if (cancelled) return;
      const arr = Array.isArray(res) ? res : (res as Paginated<Competition>).results;
      setComps(arr);
    }).catch(() => { if (!cancelled) setComps([]); });
    return () => { cancelled = true; };
  }, [hgclass, data?.rank_date]);

  const lastDayByComp = useMemo(() => {
    const m = new Map<number, string>();
    if (comps) for (const c of comps) m.set(c.id, c.last_day);
    return m;
  }, [comps]);

  const buckets = useMemo(() => {
    const empty = { comps36: [] as Competition[], comps24: [] as Competition[], comps12: [] as Competition[] };
    if (!comps || !data?.rank_date) return empty;
    const rankDate = new Date(data.rank_date + 'T00:00:00Z');
    const back12 = subMonthsUTC(rankDate, 12);
    const back24 = subMonthsUTC(rankDate, 24);
    const back36 = subMonthsUTC(rankDate, 36);
    const inWindow = comps.filter((c) => {
      if (!c.released) return false;
      const last = new Date(c.last_day + 'T00:00:00Z');
      return last >= back36 && last < rankDate;
    }).sort((a, b) => (a.last_day < b.last_day ? 1 : -1));
    const out = { comps36: [] as Competition[], comps24: [] as Competition[], comps12: [] as Competition[] };
    for (const c of inWindow) {
      const last = new Date(c.last_day + 'T00:00:00Z');
      if (last < back24) out.comps36.push(c);
      else if (last < back12) out.comps24.push(c);
      else out.comps12.push(c);
    }
    return out;
  }, [comps, data?.rank_date]);

  return (
    <>
      <Header />
      <Nav active="rankings" />

      <main className="shell">
        {error && <pre style={{ color: 'crimson' }}>{error}</pre>}
        {!data && !error && <p>Loading…</p>}

        {data && data.rankings.length === 0 && (
          <div style={{
            border: '1px dashed var(--ink-dim)', padding: 36, marginTop: 20,
            textAlign: 'center', fontFamily: 'var(--mono)', fontSize: 13, color: 'var(--ink-dim)',
          }}>
            No ranking snapshots yet for this class.
            {hgclass !== 3 && <> Try switching to Class 3 (Paragliding) — that's where the seeded data lives.</>}
          </div>
        )}

        {data && data.rankings.length > 0 && (
          <>
            <div className="lift lift--1" style={{ marginTop: 0 }}>
              <button
                type="button"
                onClick={() => setCompsOpen((v) => !v)}
                aria-expanded={compsOpen}
                className="h-section"
                style={{
                  marginTop: 0, marginBottom: 6,
                  background: 'transparent', border: 0, padding: 0,
                  cursor: 'pointer',
                  textAlign: 'left', display: 'flex', alignItems: 'baseline', gap: 12,
                }}
              >
                <span style={{ fontSize: 18, color: 'var(--magenta)', lineHeight: 1 }}>
                  {compsOpen ? '▼' : '▶'}
                </span>
                Included competitions
              </button>
              {compsOpen && (
              <>
              <p style={{
                fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)',
                letterSpacing: '0.06em', marginTop: 4, marginBottom: 14,
              }}>
                US in <b style={{ color: 'var(--magenta)' }}>red</b> · foreign in <span style={{ color: 'var(--cyan)' }}>blue</span> · format: title · short-code · brought-points
              </p>
              {comps === null ? (
                <p style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-faint)' }}>Loading competitions…</p>
              ) : (
                <div style={{ maxHeight: 220, overflowY: 'auto', border: '1px solid var(--paper-edge)' }}>
                  <table className="tbl tbl-compact" style={{ marginBottom: 0, tableLayout: 'fixed', width: '100%' }}>
                    <colgroup>
                      <col style={{ width: '33.333%' }} />
                      <col style={{ width: '33.333%' }} />
                      <col style={{ width: '33.334%' }} />
                    </colgroup>
                    <thead style={{ position: 'sticky', top: 0, zIndex: 1, background: 'var(--paper-bright)' }}>
                      <tr>
                        <th>36 Months</th>
                        <th>24 Months</th>
                        <th>12 Months</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Array.from({
                        length: Math.max(buckets.comps36.length, buckets.comps24.length, buckets.comps12.length),
                      }).map((_, i) => (
                        <tr key={i}>
                          <CompBucketCell comp={buckets.comps36[i]} />
                          <CompBucketCell comp={buckets.comps24[i]} />
                          <CompBucketCell comp={buckets.comps12[i]} />
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              </>
              )}
            </div>

            <div className="lift lift--3" style={{
              display: 'flex', alignItems: 'baseline', justifyContent: 'space-between',
              gap: 24, marginTop: 48, marginBottom: 16, flexWrap: 'wrap',
            }}>
              <h2 className="h-section" style={{ margin: 0 }}>Final Ranking</h2>
              <label style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
                <span style={{
                  fontFamily: 'var(--mono)', fontSize: 10, letterSpacing: '0.18em',
                  textTransform: 'uppercase', color: 'var(--ink-dim)',
                }}>Snapshot</span>
                <select
                  value={data.rank_date ?? ''}
                  onChange={(e) => setDate(e.target.value)}
                  style={{
                    fontFamily: 'var(--mono)', fontSize: 14, padding: '6px 10px',
                    border: '1px solid var(--ink)', background: 'var(--paper-bright)',
                    color: 'var(--ink)', cursor: 'pointer',
                  }}
                >
                  {data.available_dates.map((d) => (
                    <option key={d} value={d}>{formatDate(d)}</option>
                  ))}
                </select>
              </label>
            </div>

            <div className="sheet lift lift--4">
              <div style={{ maxHeight: 620, overflowY: 'auto' }}>
              <table className="tbl" style={{ tableLayout: 'fixed', width: '100%' }}>
                <colgroup>
                  <col style={{ width: 50 }} />
                  <col />
                  <col style={{ width: 46 }} />
                  <col style={{ width: 86 }} />
                  <col style={{ width: 46 }} />
                  <col style={{ width: 86 }} />
                  <col style={{ width: 46 }} />
                  <col style={{ width: 86 }} />
                  <col style={{ width: 46 }} />
                  <col style={{ width: 86 }} />
                  <col style={{ width: 80 }} />
                </colgroup>
                <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
                  <tr>
                    <th>Pos</th>
                    <th>Pilot</th>
                    <th colSpan={2}>Comp 1</th>
                    <th colSpan={2}>Comp 2</th>
                    <th colSpan={2}>Comp 3</th>
                    <th colSpan={2}>Comp 4</th>
                    <th style={{ textAlign: 'right' }}>Points</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((r) => (
                    <tr key={r.id} className={podiumClass(r.rank)}>
                      <td>
                        <span className="pos">{r.rank}</span>
                      </td>
                      <td>
                        <Link to={`/pilot/${r.pilot}`} className="pilot-name">
                          {r.pilot_name}
                        </Link>
                      </td>
                      <CompCell slot={r.top_four[0]} lastDayByComp={lastDayByComp} />
                      <CompCell slot={r.top_four[1]} lastDayByComp={lastDayByComp} />
                      <CompCell slot={r.top_four[2]} lastDayByComp={lastDayByComp} />
                      <CompCell slot={r.top_four[3]} lastDayByComp={lastDayByComp} />
                      <td className="points-cell">{r.points.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            </div>

            <p style={{
              fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)',
              letterSpacing: '0.04em', marginTop: 12,
            }}>
              {filtered.length} pilots ranked · scroll the table to see ranks 16–{filtered.length}
            </p>
          </>
        )}
      </main>

      <Foot />
    </>
  );
}
