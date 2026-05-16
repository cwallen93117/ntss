// Shared chrome — single tight header (brand + class selector + auth state),
// nav strip, and footer. Per-page decorative chrome (collar / coords / sheet
// tags) was removed in Phase 3.5 — it confused users without conveying real
// information.
import { Link } from 'react-router-dom';
import { useGliderClass, CLASS_LABELS, Hgclass } from '../lib/glider-class';
import { useAuth } from '../lib/auth';

export type ActiveSection = 'rankings' | 'competitions' | 'pilots' | 'submit';

export function BrandMark() {
  // USHPA-styled mark: cobalt shield with red wing chevron.
  return (
    <svg className="mark" viewBox="0 0 40 40" fill="none" aria-hidden="true">
      <rect x="2" y="2" width="36" height="36" rx="2" fill="var(--ink)" />
      <path d="M8 28 L20 12 L32 28 M14 28 L20 20 L26 28"
            stroke="var(--magenta)" strokeWidth="2.4"
            strokeLinejoin="round" strokeLinecap="round" fill="none" />
      <rect x="2" y="32" width="36" height="6" fill="var(--magenta)" />
    </svg>
  );
}

export function Header({ asOf }: { asOf?: string | null }) {
  const { hgclass, setHgclass } = useGliderClass();
  return (
    <header className="ntss-header">
      <Link to="/" className="brand-link">
        <BrandMark />
        <div className="brand-text">
          <div className="brand-name">NTSS</div>
          <div className="brand-tag">National Team Selection Series · USHPA</div>
        </div>
      </Link>

      <div className="header-controls">
        <label className="class-picker">
          <span className="class-label">Class</span>
          <select
            value={hgclass}
            onChange={(e) => setHgclass(Number(e.target.value) as Hgclass)}
          >
            <option value={3}>Class 3 — Paragliding</option>
            <option value={1}>Class 1 — Hang gliding (flex)</option>
            <option value={5}>Class 5 — Hang gliding (rigid)</option>
          </select>
        </label>
        {asOf && (
          <span className="as-of">
            <span className="as-of-label">As of</span>
            <span className="as-of-date">{asOf}</span>
          </span>
        )}
      </div>
    </header>
  );
}

export function Nav({ active }: { active: ActiveSection }) {
  const { user, logout } = useAuth();
  const cls = (s: ActiveSection) => (s === active ? 'is-active' : undefined);

  const isOrganizer = user?.is_superuser || (user?.role === 'organizer' && user?.organizer_verified);

  return (
    <nav className="nav">
      <Link to="/" className={cls('rankings')}>▦ Rankings</Link>
      <Link to="/competitions" className={cls('competitions')}>⌖ Competitions</Link>
      <Link to="/pilots" className={cls('pilots')}>◇ Pilots</Link>

      <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 18 }}>
        {isOrganizer && (
          <Link to="/submit" className={cls('submit')}>↗ Submit Results</Link>
        )}
        {user?.is_superuser && (
          <a href="/admin/" target="_blank" rel="noreferrer" className="nav-extra">⚙ Admin</a>
        )}
        {user ? (
          <span className="nav-user">
            <span className="nav-user-name">{user.username}</span>
            <button type="button" onClick={() => logout()} className="nav-link-btn">Sign out</button>
          </span>
        ) : (
          <Link to="/login" className="nav-extra">Sign in</Link>
        )}
      </div>
    </nav>
  );
}

export function Foot({ note, right }: { note?: React.ReactNode; right?: React.ReactNode }) {
  const { hgclass } = useGliderClass();
  const fallback = `Class ${hgclass} (${CLASS_LABELS[hgclass].split(' — ')[1]})`;
  return (
    <footer className="foot">
      <div>
        <div className="legend">
          <span><i className="us"></i> US comp (◆)</span>
          <span><i className="foreign"></i> Foreign comp</span>
          <span><i className="devalued"></i> Devalued (≥24 mo)</span>
        </div>
        {note && <div style={{ marginTop: 10, color: 'var(--ink-faint)' }}>{note}</div>}
      </div>
      <div className="right">
        <div>USHPA Competition Committee</div>
        <div>{right || fallback}</div>
      </div>
    </footer>
  );
}
