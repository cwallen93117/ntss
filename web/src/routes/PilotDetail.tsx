import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, PilotDetailResponse } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';

function initials(first: string, last: string) {
  return ((first?.[0] ?? '') + (last?.[0] ?? '')).toUpperCase();
}

function podiumClass(rank: number) {
  if (rank === 1) return 'is-podium-1';
  if (rank === 2) return 'is-podium-2';
  if (rank === 3) return 'is-podium-3';
  return '';
}

export function PilotDetail() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<PilotDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    api.pilot(Number(id)).then(setData).catch((e) => setError(String(e)));
  }, [id]);

  // Derive trajectory bar heights from rank (lower rank = taller bar)
  const trajectory = useMemo(() => {
    if (!data) return [];
    const sorted = [...data.history].sort((a, b) => a.rank_date.localeCompare(b.rank_date));
    const maxRank = Math.max(20, ...sorted.map((h) => h.rank));
    return sorted.map((h) => {
      const pct = Math.max(28, 100 - ((h.rank - 1) / maxRank) * 92);
      const isPodium = h.rank <= 3;
      return { h, pct, isPodium };
    });
  }, [data]);

  const current = data?.history[0];
  const careerBest = data ? data.history.reduce(
    (best, h) => h.rank < best ? h.rank : best, 999,
  ) : 0;

  if (error) return <pre style={{ color: 'crimson' }}>{error}</pre>;
  if (!data) return <p style={{ padding: 32 }}>Loading…</p>;
  const { pilot, history } = data;

  return (
    <>
      <Header asOf={current?.rank_date} />
      <Nav active="pilots" />

      <main className="shell">
        <div style={{ marginBottom: 18 }}>
          <Link to="/pilots" style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.06em', color: 'var(--ink-dim)', textDecoration: 'none' }}>
            ← all pilots
          </Link>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 22, marginBottom: 24 }}>
          <svg viewBox="0 0 60 60" style={{ width: 64, height: 64, flex: 'none' }}>
            <circle cx="30" cy="30" r="29" fill="none" stroke="var(--ink)" strokeWidth="1" />
            <circle cx="30" cy="30" r="22" fill="var(--magenta)" opacity="0.15" />
            <text x="30" y="36" textAnchor="middle"
                  fontFamily="var(--serif)" fontSize="22" fontWeight="500"
                  fill="var(--ink)">{initials(pilot.first_name, pilot.last_name)}</text>
          </svg>
          <div>
            <h1 style={{ fontFamily: 'var(--serif)', fontVariationSettings: "'opsz' 144, 'wght' 380, 'SOFT' 30", fontSize: 'clamp(34px, 5vw, 48px)', lineHeight: 1, margin: 0, letterSpacing: '-0.01em' }}>
              {pilot.first_name} <em style={{ fontStyle: 'italic', fontVariationSettings: "'opsz' 144, 'wght' 320, 'SOFT' 100", color: 'var(--magenta)' }}>{pilot.last_name}</em>
            </h1>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.14em', color: 'var(--ink-dim)', textTransform: 'uppercase', marginTop: 8 }}>
              {pilot.civl_id ? `CIVL ${pilot.civl_id} · ` : ''}USHPA member
            </div>
          </div>
        </div>


        <div className="stats lift lift--1">
          <div className="stat">
            <div className="label">Best Rank · Career</div>
            <div className="value">{careerBest === 999 ? '—' : String(careerBest).padStart(2, '0')}</div>
            <div className="delta">{history.length} snapshot{history.length === 1 ? '' : 's'}</div>
          </div>
          <div className="stat">
            <div className="label">Snapshots Tracked</div>
            <div className="value">{history.length}</div>
            <div className="delta">
              {history.length > 0 && `${history[history.length-1].rank_date.slice(0,4)}–${history[0].rank_date.slice(0,4)}`}
            </div>
          </div>
          <div className="stat">
            <div className="label">Highest Single Score</div>
            <div className="value">
              {Math.max(0, ...history.flatMap((h) => h.top_four.map((c) => c.pts))).toLocaleString()}
            </div>
            <div className="delta">across all snapshots</div>
          </div>
          <div className="stat">
            <div className="label">Quality Pts (current)</div>
            <div className="value">
              {current ? (current.rank <= 15 ? 45 : current.rank <= 30 ? 30 : current.rank <= 45 ? 20 : current.rank <= 60 ? 15 : current.rank <= 75 ? 10 : current.rank <= 80 ? 5 : 0) : '—'}
            </div>
            <div className="delta">brought to comps</div>
          </div>
        </div>

        {trajectory.length > 0 && (
          <>
            <p className="eyebrow" style={{ marginTop: 32 }}>▾ Trajectory</p>
            <h2 className="h-section lift lift--2">
              {trajectory.length}-snapshot ranking history
            </h2>

            <div className="sheet lift lift--3" style={{ padding: '24px 28px' }}>
              <div style={{
                display: 'grid',
                gridTemplateColumns: `repeat(${trajectory.length}, 1fr)`,
                alignItems: 'end',
                gap: 16,
                height: 170,
              }}>
                {trajectory.map(({ h, pct, isPodium }) => {
                  const color = isPodium ? 'var(--magenta)' : 'var(--cyan)';
                  const isCurrent = h.id === current?.id;
                  return (
                    <div key={h.id} style={{ textAlign: 'center' }}>
                      <div style={{
                        height: `${pct}%`,
                        background: `linear-gradient(180deg, ${color} 0%, transparent 80%)`,
                        borderBottom: `${isCurrent ? 3 : 2}px solid ${color}`,
                        position: 'relative',
                      }}>
                        <span style={{
                          position: 'absolute', top: -22, left: '50%',
                          transform: 'translateX(-50%)',
                          fontFamily: 'var(--mono)', fontSize: 11,
                          color, fontWeight: isPodium ? 700 : 600,
                        }}>#{String(h.rank).padStart(2, '0')}</span>
                      </div>
                      <div style={{
                        fontFamily: 'var(--mono)', fontSize: 10,
                        color: isCurrent ? 'var(--ink)' : 'var(--ink-dim)',
                        marginTop: 6, letterSpacing: '0.1em',
                        fontWeight: isCurrent ? 600 : 400,
                      }}>{h.rank_date.slice(0, 4)}</div>
                      <div style={{
                        fontFamily: 'var(--mono)', fontSize: 10,
                        color: isCurrent ? 'var(--ink)' : 'var(--ink-faint)',
                        fontWeight: isCurrent ? 600 : 400,
                      }}>{h.points.toLocaleString()} pts</div>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}

        <p className="eyebrow" style={{ marginTop: 34 }}>▾ Snapshots</p>
        <h2 className="h-section lift lift--4">Annual contributing competitions</h2>

        {history.length === 0 ? (
          <p style={{ color: 'var(--ink-faint)', fontFamily: 'var(--mono)', fontSize: 12 }}>
            No ranking snapshots yet for this pilot.
          </p>
        ) : (
          <div className="sheet lift lift--5">
            <div className="sheet-tag">Pilot · <b>P-{pilot.id}</b></div>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Snapshot</th>
                  <th style={{ textAlign: 'right' }}>Rank</th>
                  <th style={{ textAlign: 'right' }}>Points</th>
                  <th>Top-4 contributing competitions</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id} className={podiumClass(h.rank)}>
                    <td><span style={{ fontFamily: 'var(--mono)', fontWeight: 600 }}>{h.rank_date}</span></td>
                    <td className="points-cell" style={{ textAlign: 'right' }}>{String(h.rank).padStart(2, '0')}</td>
                    <td className="points-cell">{h.points.toLocaleString()}</td>
                    <td style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-dim)', lineHeight: 1.7 }}>
                      {h.top_four.length === 0 ? <span style={{ color: 'var(--ink-faint)' }}>—</span> : h.top_four.map((c, i) => (
                        <span key={c.comp_id}>
                          {i > 0 && ' · '}
                          <b style={{ color: 'var(--magenta)' }}>{c.pts}</b>{' '}
                          <Link to={`/comp/${c.comp_id}`} style={{ color: 'inherit', textDecoration: 'none' }}>
                            {c.title}
                          </Link>
                        </span>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

      </main>

      <Foot
        note={'A pilot’s rank determines NTSS quality-points-brought to a competition: top-15 → 45 pts, top-30 → 30 pts, … top-80 → 5 pts.'}
        right={`Card last updated · ${current?.rank_date ?? '—'}`}
      />
    </>
  );
}
