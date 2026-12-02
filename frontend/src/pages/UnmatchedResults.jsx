import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiErrorMessage } from '../services/tests';
import {
  announceMachineResultsChanged,
  getMachineResultFailureCounts,
  getMachineResultFailures,
  resolveMachineResultFailure,
} from '../services/machineResults';
import '../styles/machine-results.css';

const STATUS_TABS = [
  { value: 'open', label: 'Open' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'all', label: 'All' },
];

const REASON_TABS = [
  { value: '', label: 'All reasons' },
  { value: 'unmatched', label: 'Unmatched' },
  { value: 'duplicate', label: 'Duplicate' },
];

const REASON_LABELS = { unmatched: 'Unmatched', duplicate: 'Duplicate' };

// What the technician should check for each kind of failure.
function nextStep(failure) {
  if (failure.reason === 'unmatched') {
    return 'No test order has this barcode or sample ID. Check the tube label against the order, make sure the order was entered, then re-import the result.';
  }
  if (failure.matched_test_id) {
    return 'This test already had a result, so the analyzer value was not applied. Compare it with the recorded result and decide whether a re-run is needed.';
  }
  return 'The same barcode appeared more than once in one import. Only the first result was applied; check whether the extra one was a re-run.';
}

const formatValue = (f) =>
  f.result_numeric != null
    ? `${Number(f.result_numeric).toLocaleString('en-US', { maximumFractionDigits: 4 })}${f.units ? ` ${f.units}` : ''}`
    : f.result_text || '—';

const formatDate = (value) =>
  value
    ? new Date(value).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
    : '—';

function ResolveModal({ failure, onCancel, onResolved }) {
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const noteRef = useRef(null);

  useEffect(() => {
    noteRef.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape' && !saving) onCancel();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onCancel, saving]);

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const updated = await resolveMachineResultFailure(failure.id, note.trim());
      onResolved(updated);
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not mark this result as resolved.'));
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="resolve-title">
      <form className="modal-card mr-resolve-modal" onSubmit={submit}>
        <h3 id="resolve-title" className="modal-title">Mark result resolved</h3>
        <p className="modal-description">
          <strong>{REASON_LABELS[failure.reason]}</strong> result for barcode{' '}
          <code className="mr-code">{failure.barcode}</code>
          {failure.test_name ? ` (${failure.test_name}, ${formatValue(failure)})` : ''}.
        </p>

        {error && (
          <div className="modal-error-banner" role="alert">
            <span>{error}</span>
          </div>
        )}

        <label className="form-label" htmlFor="resolve-note">
          What was done? <span className="mr-optional">(optional)</span>
        </label>
        <textarea
          id="resolve-note"
          ref={noteRef}
          className="form-input mr-note-input"
          rows={3}
          maxLength={500}
          placeholder="e.g. Relabeled tube and re-imported; result applied to test #12."
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        <p className="mr-note-count">{note.length}/500</p>

        <div className="modal-actions">
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={saving} id="confirm-resolve-btn">
            {saving ? 'Saving…' : 'Mark Resolved'}
          </button>
        </div>
      </form>
    </div>
  );
}

export default function UnmatchedResults() {
  const [statusFilter, setStatusFilter] = useState('open');
  const [reasonFilter, setReasonFilter] = useState('');
  const [search, setSearch] = useState('');
  const [failures, setFailures] = useState([]);
  const [counts, setCounts] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [expanded, setExpanded] = useState(() => new Set());
  const [resolving, setResolving] = useState(null);
  const [banner, setBanner] = useState('');

  useEffect(() => {
    let ignore = false;
    Promise.all([
      getMachineResultFailures({ status: statusFilter, reason: reasonFilter || undefined }),
      getMachineResultFailureCounts(),
    ])
      .then(([list, totals]) => {
        if (ignore) return;
        setFailures(list);
        setCounts(totals);
        setError('');
      })
      .catch((err) => {
        if (!ignore) setError(apiErrorMessage(err, 'Failed to load machine results.'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [statusFilter, reasonFilter, reloadKey]);

  const reload = () => {
    setLoading(true);
    setReloadKey((k) => k + 1);
  };

  const changeStatus = (value) => {
    if (value === statusFilter) return;
    setLoading(true);
    setStatusFilter(value);
  };

  const changeReason = (value) => {
    if (value === reasonFilter) return;
    setLoading(true);
    setReasonFilter(value);
  };

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return failures;
    return failures.filter((f) =>
      [f.barcode, f.test_name, f.message].some((v) => (v || '').toLowerCase().includes(term))
    );
  }, [failures, search]);

  const toggleExpanded = (id) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const cancelResolve = useCallback(() => setResolving(null), []);

  const handleResolved = (updated) => {
    setResolving(null);
    setFailures((prev) =>
      statusFilter === 'open' ? prev.filter((f) => f.id !== updated.id) : prev.map((f) => (f.id === updated.id ? updated : f))
    );
    setCounts((prev) =>
      prev
        ? {
            ...prev,
            open: Math.max(0, prev.open - 1),
            [`open_${updated.reason}`]: Math.max(0, prev[`open_${updated.reason}`] - 1),
            resolved: prev.resolved + 1,
          }
        : prev
    );
    setBanner(`Result for barcode ${updated.barcode} marked resolved.`);
    setTimeout(() => setBanner(''), 4000);
    announceMachineResultsChanged();
  };

  const emptyMessage =
    statusFilter === 'open' && !reasonFilter && !search
      ? {
          title: 'All clear',
          desc: 'There are no unmatched or duplicate machine results to review. Results appear here when an analyzer import cannot apply a result to a test order.',
        }
      : { title: 'No matching results', desc: 'No machine results match the current filters.' };

  return (
    <div className="page-container">
      <div className="detail-header-card mr-header">
        <div className="header-text-block">
          <div className="header-title-row">
            <h1 className="patient-full-name">Unmatched Machine Results</h1>
          </div>
          <p className="patient-sub-meta">
            Analyzer results that could not be applied to a test order. Review what failed and why, then mark each one
            resolved once it has been handled.
          </p>
        </div>
        {counts && (
          <div className="mr-stats" aria-label="Summary">
            <div className={`mr-stat ${counts.open > 0 ? 'mr-stat-alert' : ''}`}>
              <span className="mr-stat-value">{counts.open}</span>
              <span className="mr-stat-label">Open</span>
            </div>
            <div className="mr-stat">
              <span className="mr-stat-value">{counts.open_unmatched}</span>
              <span className="mr-stat-label">Unmatched</span>
            </div>
            <div className="mr-stat">
              <span className="mr-stat-value">{counts.open_duplicate}</span>
              <span className="mr-stat-label">Duplicate</span>
            </div>
            <div className="mr-stat">
              <span className="mr-stat-value">{counts.resolved}</span>
              <span className="mr-stat-label">Resolved</span>
            </div>
          </div>
        )}
      </div>

      {banner && (
        <div className="alert alert-success" role="status">
          <span>{banner}</span>
        </div>
      )}

      <div className="mr-toolbar">
        <div className="mr-segmented" role="group" aria-label="Filter by status">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab.value}
              type="button"
              className={statusFilter === tab.value ? 'active' : ''}
              aria-pressed={statusFilter === tab.value}
              onClick={() => changeStatus(tab.value)}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="mr-segmented" role="group" aria-label="Filter by reason">
          {REASON_TABS.map((tab) => (
            <button
              key={tab.value || 'all'}
              type="button"
              className={reasonFilter === tab.value ? 'active' : ''}
              aria-pressed={reasonFilter === tab.value}
              onClick={() => changeReason(tab.value)}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="search-input-wrap mr-search">
          <svg className="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            type="text"
            className="search-input"
            placeholder="Search barcode or test name..."
            aria-label="Search barcode or test name"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={reload} disabled={loading} id="refresh-machine-results-btn">
          Refresh
        </button>
      </div>

      {loading ? (
        <div className="loading-card">
          <div className="spinner-large" />
          <p className="loading-text">Loading machine results...</p>
        </div>
      ) : error ? (
        <div className="error-card">
          <h2 className="error-title">Unable to Load Machine Results</h2>
          <p className="error-desc">{error}</p>
          <button type="button" className="btn btn-secondary" onClick={reload}>
            Retry
          </button>
        </div>
      ) : visible.length === 0 ? (
        <div className="not-found-card mr-empty">
          <h2 className="not-found-title">{emptyMessage.title}</h2>
          <p className="not-found-desc">{emptyMessage.desc}</p>
        </div>
      ) : (
        <div className="table-card tests-table-wrapper">
          <table className="tests-table mr-table">
            <thead>
              <tr>
                <th>Reason</th>
                <th>Barcode</th>
                <th>Analyzer Result</th>
                <th>Why It Failed</th>
                <th>Received</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((f) => {
                const isOpen = !f.resolved_at;
                const isExpanded = expanded.has(f.id);
                return (
                  <Fragment key={f.id}>
                    <tr className={isOpen ? `mr-row mr-row-${f.reason}` : 'mr-row mr-row-resolved'}>
                      <td>
                        <span className={`mr-reason mr-reason-${f.reason}`}>{REASON_LABELS[f.reason]}</span>
                        {!isOpen && <span className="mr-resolved-tag">Resolved</span>}
                      </td>
                      <td>
                        <code className="mr-code">{f.barcode}</code>
                      </td>
                      <td>
                        <div className="mr-test-name">{f.test_name || 'Unknown test'}</div>
                        <div className="mr-value">{formatValue(f)}</div>
                      </td>
                      <td className="mr-message">{f.message}</td>
                      <td className="mr-received">
                        {formatDate(f.created_at)}
                        {f.imported_by?.name && <div className="mr-sub">by {f.imported_by.name}</div>}
                      </td>
                      <td>
                        <div className="mr-actions">
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => toggleExpanded(f.id)}
                            aria-expanded={isExpanded}
                            aria-controls={`mr-details-${f.id}`}
                          >
                            {isExpanded ? 'Hide Details' : 'Details'}
                          </button>
                          {isOpen && (
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => setResolving(f)}
                              id={`resolve-${f.id}-btn`}
                            >
                              Mark Resolved
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="mr-details-row" id={`mr-details-${f.id}`}>
                        <td colSpan={6}>
                          <div className="mr-details">
                            <div>
                              <h3 className="mr-details-heading">What to check</h3>
                              <p className="mr-details-text">{nextStep(f)}</p>
                              {f.matched_test_id && (
                                <Link
                                  to={`/patients/${f.matched_patient_id}/tests/${f.matched_test_id}`}
                                  className="btn btn-secondary btn-sm"
                                >
                                  View Test #{f.matched_test_id}
                                  {f.matched_test_name ? ` (${f.matched_test_name})` : ''} →
                                </Link>
                              )}
                            </div>
                            <div>
                              <h3 className="mr-details-heading">Raw analyzer line</h3>
                              <pre className="mr-raw">{f.raw_line || 'Not recorded'}</pre>
                              {f.import_batch_id && <p className="mr-sub">Import batch {f.import_batch_id}</p>}
                            </div>
                            {!isOpen && (
                              <div>
                                <h3 className="mr-details-heading">Resolution</h3>
                                <p className="mr-details-text">
                                  Resolved {formatDate(f.resolved_at)}
                                  {f.resolved_by?.name ? ` by ${f.resolved_by.name}` : ''}.
                                </p>
                                {f.resolution_note && <p className="mr-details-text mr-note">“{f.resolution_note}”</p>}
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {resolving && <ResolveModal failure={resolving} onCancel={cancelResolve} onResolved={handleResolved} />}
    </div>
  );
}
