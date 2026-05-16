// Auth context — session-based. Reads csrftoken cookie, exposes login/logout/me.

import { createContext, useCallback, useContext, useEffect, useState, ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';

export type Role = 'viewer' | 'organizer' | 'admin';

export type User = {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  is_superuser: boolean;
  is_staff: boolean;
  role: Role;
  organizer_verified: boolean;
  hgclass: number | null;
};

type Ctx = {
  user: User | null;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<Ctx | null>(null);

function readCookie(name: string): string | null {
  const m = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
  return m ? decodeURIComponent(m[1]) : null;
}

async function api<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers = new Headers(opts.headers || {});
  if (opts.method && opts.method !== 'GET') {
    const csrf = readCookie('csrftoken');
    if (csrf) headers.set('X-CSRFToken', csrf);
    if (!headers.has('Content-Type') && opts.body && typeof opts.body === 'string') {
      headers.set('Content-Type', 'application/json');
    }
  }
  const res = await fetch(path, { ...opts, headers, credentials: 'same-origin' });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || body.detail || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetch('/api/auth/me/', { credentials: 'same-origin' })
      .then(async (r) => {
        if (r.ok) setUser(await r.json());
      })
      .finally(() => setIsLoading(false));
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const u = await api<User>('/api/auth/login/', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    setUser(u);
    return u;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api('/api/auth/logout/', { method: 'POST' });
    } finally {
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): Ctx {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

/** Guard component — wrap a protected route. */
export function RequireRole({ role, children }: { role: 'organizer' | 'admin'; children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const loc = useLocation();
  if (isLoading) {
    return (
      <div style={{ padding: 48, fontFamily: 'var(--mono)', color: 'var(--ink-faint)' }}>
        Checking session…
      </div>
    );
  }
  if (!user) {
    return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname)}`} replace />;
  }
  // Superusers always pass
  if (user.is_superuser) return <>{children}</>;
  if (role === 'organizer' && !(user.role === 'organizer' && user.organizer_verified)) {
    return <NoPermissionPage role="organizer" />;
  }
  if (role === 'admin' && user.role !== 'admin') {
    return <NoPermissionPage role="admin" />;
  }
  return <>{children}</>;
}

function NoPermissionPage({ role }: { role: string }) {
  return (
    <main style={{
      maxWidth: 520, margin: '80px auto', padding: 32,
      fontFamily: 'var(--sans)', textAlign: 'center',
    }}>
      <p style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.18em', color: 'var(--magenta)' }}>
        ▾ ACCESS DENIED
      </p>
      <h1 style={{ fontFamily: 'var(--serif)', fontVariationSettings: "'opsz' 144, 'wght' 360", fontSize: 36 }}>
        You're not a {role}.
      </h1>
      <p style={{ color: 'var(--ink-dim)', maxWidth: 420, margin: '12px auto' }}>
        Only verified {role}s can access this page. If you organize a USHPA-sanctioned competition,
        email <a href="mailto:comp@ushpa.org">comp@ushpa.org</a> to have your account verified.
      </p>
    </main>
  );
}
