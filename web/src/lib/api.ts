// Thin wrapper around fetch + types for the NTSS public API.

import type { Hgclass } from './glider-class';
export type { Hgclass };

export type TopFour = {
  comp_id: number;
  title: string;
  pts: number;
  foreign_comp: boolean;
};

export type Ranking = {
  id: number;
  rank_date: string;
  rank: number;
  points: number;
  pilot: number;
  pilot_name: string;
  top_four: TopFour[];
  hgclass: Hgclass;
};

export type RankingsResponse = {
  rank_date: string | null;
  class: Hgclass;
  rankings: Ranking[];
  available_dates: string[];
};

export type Competition = {
  id: number;
  title: string;
  first_day: string;
  last_day: string;
  foreign_comp: boolean;
  brought_pts: number;
  hgclass: Hgclass;
  released: boolean;
};

export type CompetitionDetail = Competition & {
  sum_task_win: number;
  winner_score: number;
  pilots: number;
  ntss_pilots: string;
  notes: string;
};

export type CompetitionResult = {
  position: number;
  score: number;
  ntss_pts: number;
  pilot_id: number;
  pilot_name: string;
};

export type Pilot = {
  id: number;
  first_name: string;
  last_name: string;
  civl_id: number | null;
  hgclass: Hgclass;
  is_foreign?: boolean;
  points?: number | null;
  current_rank?: number | null;
  current_points?: number | null;
};

export type PilotDetailResponse = {
  pilot: Pilot;
  history: Ranking[];
};

export type CompDetailResponse = {
  competition: CompetitionDetail;
  results: CompetitionResult[];
};

export type Paginated<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

async function fetchJson<T>(path: string): Promise<T> {
  const r = await fetch(path, { credentials: 'same-origin' });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText} for ${path}`);
  return r.json() as Promise<T>;
}

const cls = (c: Hgclass) => `class=${c}`;

export const api = {
  rankings: (c: Hgclass = 3, date?: string) =>
    fetchJson<RankingsResponse>(
      `/api/public/rankings/?${cls(c)}${date ? `&date=${date}` : ''}`,
    ),
  pilot: (id: number) => fetchJson<PilotDetailResponse>(`/api/public/pilots/${id}/`),
  competition: (id: number) => fetchJson<CompDetailResponse>(`/api/public/competitions/${id}/`),
  competitionsList: (c: Hgclass = 3) =>
    fetchJson<Competition[] | Paginated<Competition>>(`/api/public/competitions/?${cls(c)}`),
  pilotsList: (c: Hgclass = 3, q = '', offset = 0) =>
    fetchJson<Paginated<Pilot>>(
      `/api/public/pilots/?${cls(c)}${q ? `&q=${encodeURIComponent(q)}` : ''}${offset ? `&offset=${offset}` : ''}`,
    ),
};
