import { apiFetch } from './client.js';

/** Build a query string, dropping empty values so filters stay optional. */
function toQuery(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return;
    search.append(key, value);
  });
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

/** GET /history with optional date, confidence and pagination filters. */
export function fetchHistory(filters = {}) {
  return apiFetch(`/history${toQuery(filters)}`);
}

/** GET /stats for the dashboard summary cards. */
export function fetchStats(filters = {}) {
  return apiFetch(`/stats${toQuery(filters)}`);
}

/** DELETE /reset. Requires the token header; the endpoint refuses without one. */
export function resetHistory(token) {
  return apiFetch('/reset', {
    method: 'DELETE',
    headers: { 'X-Reset-Token': token },
  });
}
