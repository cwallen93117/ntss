import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Competition, Paginated, RankingsResponse } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';

function podiumClass(rank: number) {
  if (rank === 1) return 'is-podium-1';
  if (rank === 2) return 'is-podium-2';
  if (rank === 3) return 'is-podium-3';
  return '';
}

function CompCell({ slot }: { slot?: RankingsResponse['rankings'][number]['top_four'][number] }) {
  if (!slot) {
    return (
      <>
        <td className="comp-pts">—</td>
        <td className="comp-ttl"></td>
      </>
    );
  }
  const color = slot.foreign_comp ? 'var(--cyan)' : 'var(--magenta)';
  return (
    <>
      <td className="comp-pts">{slot.pts}</td>
      <td className="comp-ttl">
        <Link to={`/comp/${slot.comp_id}`}
              style={{ color, fontWeight: slot.foreign_comp ? 400 : 600, textDecoration: 'none' }}>
          {slot.title}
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

function CompBucketCell({ comp }: { comp?: Competition }) {
  if (!comp) return <td></td>;
  const isUS = !comp.foreign_comp;
  return (
    <td>
      <Link
        to={`/comp/${comp.id}`}
        style={{
          color: isUS ? 'var(--magenta)' : 'var(--cyan)',
          fontWeight: isUS ? 700 : 400,
          textDecoration: 'none',
        }}
      >
        {comp.title}{' '}
        <span style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-faint)' }}>
          ({comp.brought_pts})
        </span>
      </Link>
    </td>
  );
}

export function Home() {
  const { hgclass } = useGliderClass();
  const [data, setData] = useState<RankingsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [date, setDate] = useState<string | undefined>(undefined);
  const [search, setSearch] = useState('');
  const [limit, setLimit] = useState(50);

  useEffect(() => {
    setData(null);
    setError(null);
    api.rankings(hgclass, date).then(setData).catch((e) => setError(String(e)));
  }, [hgclass, date]);

  // When class changes, drop a stale date selection so we re-default to latest
  useEffect(() => { setDate(undefined); }, [hgclass]);

  const filtered = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    if (!q) return data.rankings;
    return data.rankings.filter((r) =>
      r.pilot_name.toLowerCase().includes(q) ||
      String(r.pilot).includes(q) ||
      r.top_four.some((c) => c.title.toLowerCase().includes(q)),
    );
  }, [data, search]);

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
      <Header asOf={data?.rank_date} />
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
            <div className="controls lift lift--1">
              <div className="field">
                <label>Snapshot Date</label>
                <select value={data.rank_date ?? ''} onChange={(e) => setDate(e.target.value)}>
                  {data.available_dates.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ flex: 1, minWidth: 220 }}>
                <label>Search</label>
                <input
                  type="text"
                  placeholder="pilot name, ID, comp title…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </div>

            <div className="lift lift--2" style={{ marginTop: 18 }}>
              <p className="eyebrow" style={{ marginTop: 0 }}>▾ Included competitions</p>
              <p style={{
                fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)',
                letterSpacing: '0.06em', marginTop: -4, marginBottom: 14,
              }}>
                US in <b style={{ color: 'var(--magenta)' }}>red</b> · foreign in <span style={{ color: 'var(--cyan)' }}>blue</span> · brought-points in parens
              </p>
              {comps === null ? (
                <p style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-faint)' }}>Loading competitions…</p>
              ) : (
                <div style={{ maxHeight: 220, overflowY: 'auto', border: '1px solid var(--paper-edge)' }}>
                  <table className="tbl" style={{ marginBottom: 0 }}>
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
            </div>

            <p className="eyebrow">▾ Standings</p>
            <h2 className="h-section lift lift--3">
              {data.rank_date ? `Final Ranking · ${new Date(data.rank_date).getUTCFullYear()}` : 'Rankings'}
            </h2>

            <div className="sheet lift lift--4">
              <table className="tbl">
                <thead>
                  <tr>
                    <th style={{ width: 80 }}>Pos</th>
                    <th>Pilot</th>
                    <th colSpan={2}>Comp 1</th>
                    <th colSpan={2}>Comp 2</th>
                    <th colSpan={2}>Comp 3</th>
                    <th colSpan={2}>Comp 4</th>
                    <th style={{ width: 90, textAlign: 'right' }}>Points</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.slice(0, limit).map((r) => (
                    <tr key={r.id} className={podiumClass(r.rank)}>
                      <td>
                        <span className="pos">
                          {String(r.rank).padStart(2, '0')}
                        </span>
                      </td>
                      <td>
                        <Link to={`/pilot/${r.pilot}`} className="pilot-name">
                          {r.pilot_name}
                        </Link>
                      </td>
                      <CompCell slot={r.top_four[0]} />
                      <CompCell slot={r.top_four[1]} />
                      <CompCell slot={r.top_four[2]} />
                      <CompCell slot={r.top_four[3]} />
                      <td className="points-cell">{r.points.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p style={{
              fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)',
              letterSpacing: '0.04em', marginTop: 18,
            }}>
              Showing 1–{Math.min(limit, filtered.length)} of {filtered.length}
              {filtered.length > limit && (
                <>
                  {' · '}
                  <a
                    href="#"
                    style={{ color: 'var(--ink-dim)', borderBottom: '1px dotted' }}
                    onClick={(e) => { e.preventDefault(); setLimit((l) => l + 50); }}
                  >Load next 50</a>
                </>
              )}
            </p>
          </>
        )}
      </main>

      <Foot
        note={'Best 4 of N from 36-month rolling window. Foreign≤2, period-3≤1, periods 2+3 combined ≤2.'}
      />
    </>
  );
}
