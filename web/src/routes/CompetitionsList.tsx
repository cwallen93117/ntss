import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Competition, Paginated } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';
import { formatDate } from '../lib/format';

export function CompetitionsList() {
  const { hgclass } = useGliderClass();
  const [comps, setComps] = useState<Competition[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  useEffect(() => {
    setComps(null);
    setError(null);
    api.competitionsList(hgclass)
      .then((d) => {
        // DRF ListAPIView returns either an array (no pagination) or a paginated wrapper
        if (Array.isArray(d)) setComps(d);
        else setComps((d as Paginated<Competition>).results);
      })
      .catch((e) => setError(String(e)));
  }, [hgclass]);

  const filtered = useMemo(() => {
    if (!comps) return [];
    const q = search.trim().toLowerCase();
    if (!q) return comps;
    return comps.filter((c) => c.title.toLowerCase().includes(q));
  }, [comps, search]);

  return (
    <>
      <Header />
      <Nav active="competitions" />

      <main className="shell">
        <div className="controls" style={{ marginTop: 0 }}>
          <div className="field" style={{ flex: 1, maxWidth: 360 }}>
            <label>Search title</label>
            <input
              type="text"
              placeholder="e.g. Rat Race, Monarca, Dunlap…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        {error && <pre style={{ color: 'crimson' }}>{error}</pre>}
        {!comps && !error && <p>Loading…</p>}

        {comps && comps.length === 0 && (
          <div style={{
            border: '1px dashed var(--ink-dim)', padding: 36, marginTop: 12,
            textAlign: 'center', fontFamily: 'var(--mono)', fontSize: 13, color: 'var(--ink-dim)',
          }}>
            No competitions for this class yet.
          </div>
        )}

        {comps && comps.length > 0 && (
          <div className="sheet">
            <div style={{ maxHeight: 620, overflowY: 'auto' }}>
            <table className="tbl">
              <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
                <tr>
                  <th style={{ width: 170 }}>Date</th>
                  <th>Title</th>
                  <th style={{ width: 90 }}>Type</th>
                  <th style={{ textAlign: 'right', width: 110 }}>Brought</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((c) => (
                  <tr key={c.id}>
                    <td style={{ fontSize: 12, color: 'var(--ink-dim)' }}>
                      {formatDate(c.last_day)}
                    </td>
                    <td>
                      <Link to={`/comp/${c.id}`} className="pilot-name">
                        {c.title}
                      </Link>
                    </td>
                    <td>
                      <span style={{
                        fontFamily: 'var(--mono)', fontSize: 10,
                        padding: '3px 8px',
                        background: c.foreign_comp ? 'transparent' : 'var(--magenta)',
                        color: c.foreign_comp ? 'var(--ink-dim)' : 'var(--paper-bright)',
                        border: c.foreign_comp ? '1px solid var(--ink-dim)' : 'none',
                        letterSpacing: '0.16em',
                      }}>{c.foreign_comp ? 'FOREIGN' : 'US'}</span>
                    </td>
                    <td className="points-cell">{c.brought_pts}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        )}

        <p style={{
          fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)',
          letterSpacing: '0.04em', marginTop: 18,
        }}>
          {comps ? `${filtered.length} of ${comps.length} competitions` : ''}
        </p>
      </main>

      <Foot />
    </>
  );
}
