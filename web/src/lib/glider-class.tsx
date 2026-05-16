// Persistent glider-class state — paragliding by default, persisted in localStorage.

import { createContext, useContext, useEffect, useState, ReactNode } from 'react';

export type Hgclass = 1 | 3 | 5;

export const CLASS_LABELS: Record<Hgclass, string> = {
  1: 'Class 1 — Hang gliding (flex)',
  3: 'Class 3 — Paragliding',
  5: 'Class 5 — Hang gliding (rigid)',
};

const STORAGE_KEY = 'ntss.hgclass';

type Ctx = { hgclass: Hgclass; setHgclass: (c: Hgclass) => void };

const GliderClassContext = createContext<Ctx | null>(null);

function readInitial(): Hgclass {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const v = raw ? Number(raw) : 3;
    if (v === 1 || v === 3 || v === 5) return v;
  } catch {
    /* localStorage may be unavailable; ignore */
  }
  return 3;
}

export function GliderClassProvider({ children }: { children: ReactNode }) {
  const [hgclass, setHgclassState] = useState<Hgclass>(readInitial);

  useEffect(() => {
    try { localStorage.setItem(STORAGE_KEY, String(hgclass)); } catch { /* ignore */ }
  }, [hgclass]);

  const setHgclass = (c: Hgclass) => setHgclassState(c);

  return (
    <GliderClassContext.Provider value={{ hgclass, setHgclass }}>
      {children}
    </GliderClassContext.Provider>
  );
}

export function useGliderClass(): Ctx {
  const ctx = useContext(GliderClassContext);
  if (!ctx) throw new Error('useGliderClass must be used within GliderClassProvider');
  return ctx;
}
