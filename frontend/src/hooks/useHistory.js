import { useCallback, useEffect, useState } from 'react';
import { fetchHistory, fetchStats } from '../api/history.js';

/**
 * Loads history records and aggregate stats for the given filters.
 *
 * Filter changes and reloads both funnel through `load`, so there is one code
 * path for loading, empty and error states. A stale response from a superseded
 * request is discarded by comparing a sequence number.
 */
export function useHistory(initialFilters = {}) {
  const [filters, setFilters] = useState(initialFilters);
  const [records, setRecords] = useState([]);
  const [stats, setStats] = useState(null);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let active = true;
    let sequence = 0;

    const load = async () => {
      const current = ++sequence;
      setLoading(true);
      setError(null);
      try {
        const [history, aggregate] = await Promise.all([fetchHistory(filters), fetchStats(filters)]);
        if (!active || current !== sequence) return;
        setRecords(history.records || []);
        setTotal(history.total ?? 0);
        setStats(aggregate);
      } catch (caught) {
        if (!active || current !== sequence) return;
        setError(caught);
        setRecords([]);
        setStats(null);
        setTotal(0);
      } finally {
        if (active && current === sequence) setLoading(false);
      }
    };

    load();
    return () => {
      active = false;
    };
  }, [filters, reloadToken]);

  const reload = useCallback(() => setReloadToken((value) => value + 1), []);

  return { filters, setFilters, records, stats, total, loading, error, reload };
}

export default useHistory;
