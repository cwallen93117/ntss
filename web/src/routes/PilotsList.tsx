import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Paginated, Pilot } from '../lib/api';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';

export function PilotsList() {
  const { hgclass } = useGliderClass();
  const [pilots, setPilots] = useState<Pilot[]>([]);
  const [count, setCount] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);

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
        <p className="eyebrow">▾ Pilots</p>
        <h2 className="h-section">Pilot directory</h2>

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
            <div style={{ fontFamily: 'var(--mono)', fontSize: 16, color: 'var(--ink)', padding: '6px 0' }}>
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
            <table className="tbl">
              <thead>
                <tr>
                  <th>Name</th>
                  <th style={{ textAlign: 'right', width: 110 }}>CIVL ID</th>
                  <th style={{ textAlign: 'right', width: 110 }}>Pilot ID</th>
                </tr>
              </thead>
              <tbody>
                {pilots.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <Link to={`/pilot/${p.id}`} className="pilot-name" style={{ fontSize: 17 }}>
                        {p.first_name} {p.last_name}
                      </Link>
                    </td>
                    <td className="points-cell" style={{ color: p.civl_id ? 'var(--ink)' : 'var(--ink-faint)' }}>
                      {p.civl_id ?? '—'}
                    </td>
                    <td className="points-cell" style={{ color: 'var(--ink-faint)', fontWeight: 400 }}>
                      {p.id}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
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
