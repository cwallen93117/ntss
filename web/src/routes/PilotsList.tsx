import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Paginated, Pilot } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';

type SortKey = 'last' | 'first' | 'rank';
type SortDir = 'asc' | 'desc';

export function PilotsList() {
  const { hgclass } = useGliderClass();
  const [pilots, setPilots] = useState<Pilot[]>([]);
  const [count, setCount] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>('last');
  const [sortDir, setSortDir] = useState<SortDir>('asc');

  function toggleSort(k: SortKey) {
    if (k === sortKey) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortKey(k); setSortDir('asc'); }
  }

  const sorted = useMemo(() => {
    const cmp = (a: Pilot, b: Pilot) => {
      let r = 0;
      if (sortKey === 'last') r = (a.last_name || '').localeCompare(b.last_name || '') || (a.first_name || '').localeCompare(b.first_name || '');
      else if (sortKey === 'first') r = (a.first_name || '').localeCompare(b.first_name || '') || (a.last_name || '').localeCompare(b.last_name || '');
      else if (sortKey === 'rank') r = (a.current_rank ?? Number.POSITIVE_INFINITY) - (b.current_rank ?? Number.POSITIVE_INFINITY);
      return sortDir === 'asc' ? r : -r;
    };
    return [...pilots].sort(cmp);
  }, [pilots, sortKey, sortDir]);

  const arrow = (k: SortKey) => sortKey === k ? (sortDir === 'asc' ? ' ▲' : ' ▼') : '';

  // Refetch when class or search changes
  useEffect(() => {
    setOffset(0);
    setPilots([]);
  }, [hgclass, q]);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api.pilotsList(hgclass, q, offset)
      .then((d: Paginated<Pilot>) => {
        setCount(d.count);
        if (offset === 0) setPilots(d.results);
        else setPilots((prev) => [...prev, ...d.results]);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, [hgclass, q, offset]);

  return (
    <>
      <Header />
      <Nav active="pilots" />

      <main className="shell">
        <div className="controls" style={{ marginTop: 0 }}>
          <div className="field" style={{ flex: 1, maxWidth: 360 }}>
            <label>Search name or CIVL ID</label>
            <input
              type="text"
              placeholder="prefix-match: e.g. 'cohn', 'josh', '4521'"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <div className="field">
            <label>Total</label>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 14, color: 'var(--ink)', padding: '6px 0' }}>
              {count.toLocaleString()}
            </div>
          </div>
        </div>

        {error && <pre style={{ color: 'crimson' }}>{error}</pre>}

        {pilots.length === 0 && !loading && !error && (
          <div style={{
            border: '1px dashed var(--ink-dim)', padding: 36, marginTop: 12,
            textAlign: 'center', fontFamily: 'var(--mono)', fontSize: 13, color: 'var(--ink-dim)',
          }}>
            {q ? 'No pilots match that prefix.' : 'No pilots for this class yet.'}
          </div>
        )}

        {pilots.length > 0 && (
          <div className="sheet">
            <div style={{ maxHeight: 620, overflowY: 'auto' }}>
              <table className="tbl">
                <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
                  <tr>
                    <th>
                      <button type="button" onClick={() => toggleSort('last')} className="th-sort">
                        Last name{arrow('last')}
                      </button>
                      <span style={{ color: 'var(--ink-mute)', margin: '0 6px' }}>·</span>
                      <button type="button" onClick={() => toggleSort('first')} className="th-sort">
                        First name{arrow('first')}
                      </button>
                    </th>
                    <th style={{ width: 90 }}>Country</th>
                    <th style={{ textAlign: 'right', width: 130 }}>
                      <button type="button" onClick={() => toggleSort('rank')} className="th-sort">
                        Current rank{arrow('rank')}
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <Link to={`/pilot/${p.id}`} className="pilot-name" style={{ fontWeight: 400 }}>
                          {p.first_name} {p.last_name}
                        </Link>
                      </td>
                      <td>
                        <span style={{
                          fontFamily: 'var(--mono)', fontSize: 10,
                          padding: '2px 8px',
                          background: p.is_foreign ? 'transparent' : 'var(--magenta)',
                          color: p.is_foreign ? 'var(--cyan)' : 'var(--paper-bright)',
                          border: p.is_foreign ? '1px solid var(--cyan)' : 'none',
                          letterSpacing: '0.16em',
                        }}>{p.is_foreign ? 'FOREIGN' : 'US'}</span>
                      </td>
                      <td className="points-cell" style={{ color: p.current_rank ? 'var(--ink)' : 'var(--ink-faint)' }}>
                        {p.current_rank ? `#${p.current_rank}` : 'unranked'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <div style={{ marginTop: 18, display: 'flex', alignItems: 'center', gap: 18 }}>
          <span style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)' }}>
            Showing {pilots.length} of {count}
          </span>
          {pilots.length < count && (
            <button
              type="button" className="btn btn--ghost"
              onClick={() => setOffset((o) => o + 50)}
              disabled={loading}
            >
              {loading ? 'Loading…' : 'Load 50 more'}
            </button>
          )}
        </div>
      </main>

      <Foot />
    </>
  );
}
