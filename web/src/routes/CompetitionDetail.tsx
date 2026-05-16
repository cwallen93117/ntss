import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, CompDetailResponse } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';

const MINSCORE_PG = 2700; // Class 3 paragliding
const MINPTS = 300;

type Contributor = { points: number; name: string; isUs: boolean };

function parseNtssPilots(text: string): Contributor[] {
  if (!text) return [];
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const m = line.match(/^(\d+)\s*:\s*(.*)$/);
      if (!m) return null;
      const pts = Number(m[1]);
      const raw = m[2];
      const isUs = /<b>.*<\/b>/.test(raw);
      const name = raw.replace(/<\/?b>/g, '').trim();
      return { points: pts, name, isUs } as Contributor;
    })
    .filter((x): x is Contributor => x !== null);
}

function podiumClass(pos: number) {
  if (pos === 1) return 'is-podium-1';
  if (pos === 2) return 'is-podium-2';
  if (pos === 3) return 'is-podium-3';
  return '';
}

export function CompetitionDetail() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<CompDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    api.competition(Number(id)).then(setData).catch((e) => setError(String(e)));
  }, [id]);

  const contributors = useMemo(
    () => parseNtssPilots(data?.competition.ntss_pilots ?? ''),
    [data?.competition.ntss_pilots],
  );

  if (error) return <pre style={{ color: 'crimson' }}>{error}</pre>;
  if (!data) return <p style={{ padding: 32 }}>Loading…</p>;
  const c = data.competition;
  const winnerScorePct = (s: number) => c.winner_score > 0 ? `${(s / c.winner_score * 100).toFixed(1)}%` : '—';
  const winner = data.results.find((r) => r.position === 1);

  // Brought-points formula trace
  const sumTop15 = contributors.slice(0, 15).reduce((a, x) => a + x.points, 0);
  const afterCap = Math.min(sumTop15, 600);
  const afterFloor = c.foreign_comp ? afterCap : Math.max(afterCap, MINPTS);
  const usCount = contributors.filter((x) => x.isUs).length;
  const foreignCount = contributors.length - usCount;

  return (
    <>
      <Header />
      <Nav active="competitions" />

      <main className="shell">
        <div style={{ marginBottom: 18 }}>
          <Link to="/competitions" style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.06em', color: 'var(--ink-dim)', textDecoration: 'none' }}>
            ← all competitions
          </Link>
        </div>

        <div style={{ marginBottom: 28 }}>
          <h1 style={{
            fontFamily: 'var(--serif)',
            fontVariationSettings: "'opsz' 144, 'wght' 360, 'SOFT' 30",
            fontSize: 'clamp(30px, 4.4vw, 44px)',
            lineHeight: 1.05, letterSpacing: '-0.01em', margin: 0,
            maxWidth: 760,
          }}>
            {c.title}
          </h1>
          <div style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-dim)', marginTop: 8, letterSpacing: '0.04em' }}>
            {c.first_day} — {c.last_day}
          </div>
          <div style={{ display: 'flex', gap: 12, marginTop: 14, flexWrap: 'wrap' }}>
            <span style={{
              fontFamily: 'var(--mono)', fontSize: 11, padding: '4px 10px',
              background: c.foreign_comp ? 'transparent' : 'var(--magenta)',
              color: c.foreign_comp ? 'var(--ink)' : 'var(--paper-bright)',
              border: c.foreign_comp ? '1px solid var(--ink)' : 'none',
              letterSpacing: '0.18em',
            }}>{c.foreign_comp ? 'FOREIGN' : 'US'}</span>
            <span style={{
              fontFamily: 'var(--mono)', fontSize: 11, padding: '4px 10px',
              border: '1px solid var(--ink)', letterSpacing: '0.18em',
            }}>{c.released ? 'RELEASED' : 'PENDING'}</span>
            {c.brought_pts >= 600 && (
              <span style={{
                fontFamily: 'var(--mono)', fontSize: 11, padding: '4px 10px',
                border: '1px solid var(--ink)', letterSpacing: '0.18em',
              }}>FULL VALIDITY</span>
            )}
          </div>
        </div>

        <div className="stats lift lift--1">
          <div className="stat">
            <div className="label">Brought Points</div>
            <div className="value">{c.brought_pts}</div>
            <div className="delta">{c.brought_pts === 600 ? 'Top-15 cap · max' : c.brought_pts === MINPTS ? 'MINPTS floor' : 'as computed'}</div>
          </div>
          <div className="stat">
            <div className="label">Winner Score</div>
            <div className="value">{c.winner_score || '—'}</div>
            <div className="delta">{winner?.pilot_name ?? ''}</div>
          </div>
          <div className="stat">
            <div className="label">Σ Task Winners</div>
            <div className="value">{c.sum_task_win.toLocaleString() || '—'}</div>
            <div className="delta">{c.sum_task_win >= MINSCORE_PG ? 'full validity' : c.sum_task_win > 0 ? 'devalued' : 'no tasks'}</div>
          </div>
          <div className="stat">
            <div className="label">Pilots Counted</div>
            <div className="value">{c.pilots || data.results.length}</div>
            <div className="delta">{usCount} US · {foreignCount} Foreign</div>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: 32, marginTop: 24 }} className="lift lift--2">
          <div>
            <p className="eyebrow">▾ Brought-points contributors</p>
            <h2 className="h-section">Top {Math.min(15, contributors.length)} · ranked by quality</h2>
            {contributors.length === 0 ? (
              <p style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-faint)' }}>
                Contributors will populate after the next recalc.
              </p>
            ) : (
              <div className="sheet">
                <div className="sheet-tag">Contrib · <b>C-{c.id}</b></div>
                <table className="tbl">
                  <thead>
                    <tr>
                      <th style={{ width: 48 }}>#</th>
                      <th>Pilot</th>
                      <th style={{ textAlign: 'right', width: 80 }}>Brought</th>
                    </tr>
                  </thead>
                  <tbody>
                    {contributors.slice(0, 15).map((p, i) => (
                      <tr key={i} className={podiumClass(i + 1)}>
                        <td><span className="pos" style={{ fontSize: 14 }}>{String(i + 1).padStart(2, '0')}</span></td>
                        <td>
                          <span className="pilot-name" style={{ fontSize: 16 }}>
                            {p.name}
                            {p.isUs && (
                              <span style={{
                                fontFamily: 'var(--mono)', fontSize: 9,
                                color: 'var(--magenta)', marginLeft: 6, fontWeight: 600,
                              }}>◆ US</span>
                            )}
                          </span>
                        </td>
                        <td className="points-cell" style={{ fontSize: 15 }}>{p.points}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div>
            <p className="eyebrow">▾ Scoring formula</p>
            <h2 className="h-section">How brought is computed</h2>
            <div style={{
              background: 'var(--paper-bright)', border: '1px solid var(--ink)',
              padding: '22px 24px', fontFamily: 'var(--mono)', fontSize: 13, lineHeight: 1.85,
            }}>
              <div style={{ color: 'var(--ink-faint)', letterSpacing: '0.06em', marginBottom: 6 }}>step 01</div>
              <div>Σ top-15 quality → <b style={{ color: 'var(--magenta)' }}>{sumTop15}</b></div>
              <div style={{ color: 'var(--ink-faint)', letterSpacing: '0.06em', margin: '14px 0 6px' }}>step 02 · cap</div>
              <div>min(Σ, <b>600</b>) → <b style={{ color: 'var(--magenta)' }}>{afterCap}</b></div>
              <div style={{ color: 'var(--ink-faint)', letterSpacing: '0.06em', margin: '14px 0 6px' }}>
                step 03 · floor ({c.foreign_comp ? 'foreign' : 'domestic'})
              </div>
              <div>
                {c.foreign_comp ? (
                  <>no MINPTS floor → <b style={{ color: 'var(--magenta)' }}>{afterFloor}</b></>
                ) : (
                  <>max(Σ, MINPTS={MINPTS}) → <b style={{ color: 'var(--magenta)' }}>{afterFloor}</b></>
                )}
              </div>
              <div style={{ color: 'var(--ink-faint)', letterSpacing: '0.06em', margin: '14px 0 6px' }}>step 04 · validity</div>
              <div>brought × min(ΣTaskWin / MINSCORE, 1)</div>
              <div>= {afterFloor} × min({c.sum_task_win} / {MINSCORE_PG}, 1)</div>
              <div style={{ color: 'var(--ink-faint)', letterSpacing: '0.06em', margin: '14px 0 6px' }}>→ result</div>
              <div style={{ fontSize: 24, color: 'var(--ink)', fontWeight: 700, letterSpacing: '-0.02em' }}>
                avail = {Math.round(afterFloor * Math.min(c.sum_task_win / MINSCORE_PG || 0, 1))}
              </div>
            </div>
          </div>
        </div>

        <p className="eyebrow" style={{ marginTop: 48 }}>▾ Final standings</p>
        <h2 className="h-section lift lift--3">Per-pilot result</h2>

        {data.results.length === 0 ? (
          <div style={{
            border: '1px dashed var(--ink-dim)', padding: 24, textAlign: 'center',
            fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-faint)',
          }}>
            Per-pilot results were not preserved for this seeded historical comp.
            New comps submitted via the organizer flow will show full results here.
          </div>
        ) : (
          <div className="sheet lift lift--4">
            <div className="sheet-tag">Result · <b>C-{c.id}</b></div>
            <table className="tbl">
              <thead>
                <tr>
                  <th style={{ width: 80 }}>Pos</th>
                  <th>Pilot</th>
                  <th style={{ textAlign: 'right' }}>Score</th>
                  <th style={{ textAlign: 'right' }}>% of winner</th>
                  <th style={{ textAlign: 'right' }}>NTSS pts</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((r) => (
                  <tr key={r.pilot_id} className={podiumClass(r.position)}>
                    <td><span className="pos"><span className="chevron"></span>{String(r.position).padStart(2, '0')}</span></td>
                    <td>
                      <Link to={`/pilot/${r.pilot_id}`} className="pilot-name">{r.pilot_name}</Link>
                    </td>
                    <td className="points-cell">{r.score.toLocaleString()}</td>
                    <td className="points-cell" style={{ color: 'var(--ink-faint)', fontWeight: 400 }}>
                      {winnerScorePct(r.score)}
                    </td>
                    <td className="points-cell" style={{ color: 'var(--magenta)' }}>{r.ntss_pts}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>

      <Foot
        note={'Per-result NTSS points = avail × pilot_score / winner_score, with winner bonus for HG (paragliding bonus = 0).'}
        right={`Last recalc · ${c.last_day}`}
      />
    </>
  );
}
