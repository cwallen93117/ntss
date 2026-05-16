import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { BrandMark } from '../components/Chrome';

export function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
      nav(params.get('next') || '/', { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main style={{
      maxWidth: 460, margin: '80px auto', padding: 24,
      fontFamily: 'var(--sans)',
    }}>
      <Link to="/" style={{
        display: 'inline-flex', alignItems: 'center', gap: 12,
        textDecoration: 'none', color: 'inherit', marginBottom: 28,
      }}>
        <BrandMark />
        <span style={{
          fontFamily: 'var(--serif)', fontVariationSettings: "'opsz' 144, 'wght' 380, 'SOFT' 30",
          fontSize: 26, letterSpacing: '-0.02em',
        }}>NTSS</span>
      </Link>

      <p className="eyebrow" style={{ margin: '0 0 6px' }}>▾ Sign in</p>
      <h1 style={{
        fontFamily: 'var(--serif)', fontVariationSettings: "'opsz' 144, 'wght' 360, 'SOFT' 30",
        fontSize: 38, letterSpacing: '-0.01em', margin: '4px 0 22px', lineHeight: 1.05,
      }}>
        Organizer access
      </h1>

      <form onSubmit={onSubmit} style={{
        background: 'var(--paper-bright)', border: '1px solid var(--ink)',
        padding: '24px 26px', boxShadow: '4px 4px 0 var(--paper-edge)',
      }}>
        <div className="field" style={{ marginBottom: 18 }}>
          <label>Username</label>
          <input type="text" autoComplete="username" required autoFocus
                 value={username} onChange={(e) => setUsername(e.target.value)} />
        </div>
        <div className="field" style={{ marginBottom: 18 }}>
          <label>Password</label>
          <input type="password" autoComplete="current-password" required
                 value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        {error && <div style={{
          fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--magenta)',
          marginBottom: 14, padding: '8px 12px', background: 'var(--magenta-soft)',
          border: '1px solid var(--magenta)',
        }}>{error}</div>}
        <button className="btn btn--magenta" type="submit" disabled={submitting} style={{ width: '100%', justifyContent: 'center' }}>
          {submitting ? 'Signing in…' : 'Sign in ↗'}
        </button>
      </form>

      <p style={{
        marginTop: 22, fontFamily: 'var(--mono)', fontSize: 11,
        color: 'var(--ink-faint)', letterSpacing: '0.04em', lineHeight: 1.7,
      }}>
        Accounts are admin-issued. Organizers email{' '}
        <a href="mailto:comp@ushpa.org" style={{ color: 'var(--ink-dim)', borderBottom: '1px dotted' }}>comp@ushpa.org</a>{' '}
        to request access.
      </p>
    </main>
  );
}
