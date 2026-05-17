// Small shared formatting helpers for dates.

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

/**
 * Format an ISO date string ("YYYY-MM-DD") as "Month D, YYYY"
 * (e.g. "March 10, 2025"). UTC-anchored to avoid local-TZ off-by-one.
 *
 * Returns '—' for nullish input; returns the input verbatim if it
 * doesn't look like an ISO date (defensive).
 */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const year = Number(m[1]);
  const month = Number(m[2]) - 1;
  const day = Number(m[3]);
  if (month < 0 || month > 11) return iso;
  return `${MONTHS[month]} ${day}, ${year}`;
}
