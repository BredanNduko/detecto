import { useMemo, useState } from 'react';
import ErrorMessage from '../components/ErrorMessage.jsx';
import HistoryChart from '../components/HistoryChart.jsx';
import Spinner from '../components/Spinner.jsx';
import StatCard from '../components/CountCard.jsx';
import { resetHistory } from '../api/history.js';
import { useHistory } from '../hooks/useHistory.js';
import { formatMs, formatPercent, formatTimestamp } from '../utils/formatters.js';

const PAGE_SIZE = 25;

export default function HistoryPage() {
  const [draft, setDraft] = useState({ start: '', end: '', minConfidence: '' });
  const [applied, setApplied] = useState({});
  const [page, setPage] = useState(0);
  const [resetOpen, setResetOpen] = useState(false);
  const [resetToken, setResetToken] = useState('');
  const [resetMessage, setResetMessage] = useState(null);
  const [resetError, setResetError] = useState(null);

  // Only the filters that were actually applied take part in the request, so
  // an empty date box never turns into an empty query parameter.
  const filters = useMemo(() => {
    const next = { limit: PAGE_SIZE, offset: page * PAGE_SIZE };
    if (applied.start) next.start_date = `${applied.start}T00:00:00`;
    if (applied.end) next.end_date = `${applied.end}T23:59:59`;
    if (applied.minConfidence !== '' && applied.minConfidence !== undefined) {
      next.min_confidence = applied.minConfidence;
    }
    return next;
  }, [applied, page]);

  const { records, stats, total, loading, error, reload } = useHistory(filters);

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const applyFilters = (event) => {
    event.preventDefault();
    setPage(0);
    setApplied({ ...draft });
  };

  const clearFilters = () => {
    setDraft({ start: '', end: '', minConfidence: '' });
    setApplied({});
    setPage(0);
  };

  const doReset = async () => {
    setResetError(null);
    setResetMessage(null);
    try {
      const result = await resetHistory(resetToken);
      setResetMessage(`Deleted ${result.deleted} record${result.deleted === 1 ? '' : 's'}.`);
      setResetOpen(false);
      setResetToken('');
      reload();
    } catch (caught) {
      setResetError(caught);
    }
  };

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <h1>History</h1>
          <p className="page__sub">Every detection stored by the backend, newest first.</p>
        </div>
        <div className="page__actions">
          <button type="button" className="btn" onClick={reload} disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
          <button type="button" className="btn btn--danger" onClick={() => setResetOpen(true)}>
            Reset history
          </button>
        </div>
      </header>

      <ErrorMessage error={error} onRetry={reload} />

      <section className="panel">
        <form className="filters" onSubmit={applyFilters}>
          <label>
            From
            <input
              type="date"
              value={draft.start}
              onChange={(event) => setDraft({ ...draft, start: event.target.value })}
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={draft.end}
              onChange={(event) => setDraft({ ...draft, end: event.target.value })}
            />
          </label>
          <label>
            Min. average confidence
            <input
              type="number"
              min="0"
              max="1"
              step="0.05"
              placeholder="e.g. 0.7"
              value={draft.minConfidence}
              onChange={(event) => setDraft({ ...draft, minConfidence: event.target.value })}
            />
          </label>
          <div className="filters__actions">
            <button type="submit" className="btn btn--primary">
              Apply filters
            </button>
            <button type="button" className="btn" onClick={clearFilters}>
              Clear
            </button>
          </div>
        </form>
      </section>

      {stats && stats.total_detections > 0 ? (
        <section className="stats">
          <StatCard label="Records" value={stats.total_detections} sub={`${total} match the current filters`} />
          <StatCard label="People counted" value={stats.total_people} sub="Sum across records" tone="accent" />
          <StatCard
            label="Average confidence"
            value={stats.average_confidence != null ? formatPercent(stats.average_confidence) : '—'}
            sub="Records with detections only"
            tone="good"
          />
          <StatCard
            label="Average inference"
            value={formatMs(stats.average_processing_time_ms)}
            sub="Mean model time"
          />
          <StatCard label="Busiest image" value={stats.max_count ?? '—'} sub="Highest single count" />
        </section>
      ) : null}

      <section className="panel">
        <header className="panel__head">
          <h2>Trend</h2>
          <p className="panel__hint">
            {records.length} record{records.length === 1 ? '' : 's'} on this page, in chronological order.
          </p>
        </header>
        <HistoryChart records={records} />
      </section>

      <section className="panel">
        <header className="panel__head">
          <h2>Records</h2>
          {total > 0 ? (
            <p className="panel__hint">
              Page {page + 1} of {pageCount}
            </p>
          ) : null}
        </header>

        {loading ? <Spinner label="Loading history…" /> : null}

        {!loading && records.length === 0 && !error ? (
          <p className="empty-note">
            No records match these filters. Run a detection on the Detection page, then
            come back. If this is unexpected, verify the backend is using the same
            database file (<code>DATABASE_PATH</code>).
          </p>
        ) : null}

        {!loading && records.length > 0 ? (
          <>
            <div className="table-scroll">
              <table className="table">
                <caption className="visually-hidden">Stored detection records</caption>
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Timestamp</th>
                    <th scope="col">People</th>
                    <th scope="col">Avg. confidence</th>
                    <th scope="col">Inference</th>
                    <th scope="col">Image</th>
                    <th scope="col">Source file</th>
                  </tr>
                </thead>
                <tbody>
                  {records.map((record) => (
                    <tr key={record.id}>
                      <td className="mono">{record.id}</td>
                      <td>{formatTimestamp(record.timestamp)}</td>
                      <td>
                        <span className={`chip${record.person_count === 0 ? ' chip--muted' : ''}`}>
                          {record.person_count}
                        </span>
                      </td>
                      <td>
                        {record.average_confidence != null
                          ? `${record.average_confidence.toFixed(3)} (${formatPercent(record.average_confidence)})`
                          : '—'}
                      </td>
                      <td className="mono">{formatMs(record.processing_time_ms)}</td>
                      <td className="mono">
                        {record.image_width && record.image_height
                          ? `${record.image_width}×${record.image_height}`
                          : '—'}
                      </td>
                      <td className="mono truncate">{record.source_filename || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="pager">
              <button
                type="button"
                className="btn"
                onClick={() => setPage((value) => Math.max(0, value - 1))}
                disabled={page === 0 || loading}
              >
                Previous
              </button>
              <span className="pager__label">
                {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {total}
              </span>
              <button
                type="button"
                className="btn"
                onClick={() => setPage((value) => (value + 1 < pageCount ? value + 1 : value))}
                disabled={page + 1 >= pageCount || loading}
              >
                Next
              </button>
            </div>
          </>
        ) : null}
      </section>

      {resetMessage ? <div className="alert alert--ok">{resetMessage}</div> : null}
      <ErrorMessage error={resetError} onDismiss={() => setResetError(null)} />

      {resetOpen ? (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="reset-title">
          <div className="modal">
            <h2 id="reset-title">Delete all detection history?</h2>
            <p>
              This permanently removes every stored record. It cannot be undone. The
              backend requires a token — enter the value of <code>RESET_TOKEN</code> from{' '}
              <code>backend/.env</code>.
            </p>
            <label>
              Reset token
              <input
                type="password"
                value={resetToken}
                onChange={(event) => setResetToken(event.target.value)}
                autoComplete="off"
                placeholder="RESET_TOKEN"
              />
            </label>
            <div className="modal__actions">
              <button type="button" className="btn" onClick={() => setResetOpen(false)}>
                Cancel
              </button>
              <button type="button" className="btn btn--danger" onClick={doReset} disabled={!resetToken}>
                Delete history
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
