import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { apiErrorMessage } from '../services/tests';
import {
  FLAG_LABELS,
  formatDate,
  formatPlainDate,
  formatReferenceRange,
  formatResultValue,
  getPortalProfile,
  getPortalResults,
} from '../services/portal';
import ResultTrendChart from '../components/ResultTrendChart';
import '../styles/portal.css';

const STATUS_FILTERS = [
  { id: 'all', label: 'All results' },
  { id: 'released', label: 'Released' },
  { id: 'in_progress', label: 'In progress' },
];

// Compare dates as yyyy-mm-dd in local time, to match <input type="date">.
const localDay = (value) => {
  const d = new Date(value);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

export function FlagBadge({ flag }) {
  if (!flag) return <span className="portal-muted">—</span>;
  const icon = flag === 'high' ? '▲' : flag === 'low' ? '▼' : '✓';
  return (
    <span className={`flag-badge flag-${flag}`}>
      <span aria-hidden="true">{icon}</span> {FLAG_LABELS[flag]}
    </span>
  );
}

export function StatusBadge({ released }) {
  return released ? (
    <span className="status-pill status-released">Released</span>
  ) : (
    <span className="status-pill status-progress">In progress</span>
  );
}

export default function PatientPortal() {
  const navigate = useNavigate();
  const [profile, setProfile] = useState(null);
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [trendTest, setTrendTest] = useState('');

  useEffect(() => {
    let ignore = false;
    Promise.all([getPortalProfile(), getPortalResults()])
      .then(([p, r]) => {
        if (ignore) return;
        setProfile(p);
        setResults(r);
        setError('');
      })
      .catch((err) => {
        if (!ignore) setError(apiErrorMessage(err, 'Unable to load your results.'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [reloadKey]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return results.filter((r) => {
      if (q && !r.test_name.toLowerCase().includes(q)) return false;
      if (statusFilter === 'released' && !r.released) return false;
      if (statusFilter === 'in_progress' && r.released) return false;
      const day = localDay(r.collection_datetime);
      if (fromDate && day < fromDate) return false;
      if (toDate && day > toDate) return false;
      return true;
    });
  }, [results, query, statusFilter, fromDate, toDate]);

  // Tests with at least two released numeric values can be charted.
  const trendOptions = useMemo(() => {
    const counts = {};
    results.forEach((r) => {
      if (r.released && r.result_numeric != null) counts[r.test_name] = (counts[r.test_name] || 0) + 1;
    });
    return Object.keys(counts).filter((name) => counts[name] >= 2).sort();
  }, [results]);

  const selectedTrend = trendOptions.includes(trendTest) ? trendTest : trendOptions[0] || '';
  const trendResults = useMemo(
    () => results.filter((r) => r.test_name === selectedTrend),
    [results, selectedTrend],
  );

  const hasFilters = query || statusFilter !== 'all' || fromDate || toDate;
  const clearFilters = () => {
    setQuery('');
    setStatusFilter('all');
    setFromDate('');
    setToDate('');
  };

  if (loading) {
    return (
      <div className="page-container">
        <div className="loading-card">
          <div className="spinner-large" />
          <p className="loading-text">Loading your results...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page-container">
        <div className="error-card">
          <h2 className="error-title">Unable to Load Results</h2>
          <p className="error-desc">{error}</p>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setLoading(true);
              setReloadKey((k) => k + 1);
            }}
          >
            Try again
          </button>
        </div>
      </div>
    );
  }

  const fullName = profile?.name || [profile?.first_name, profile?.last_name].filter(Boolean).join(' ') || 'Patient';
  const initials = fullName.split(/\s+/).map((part) => part[0]).join('').slice(0, 2).toUpperCase();
  const releasedCount = results.filter((r) => r.released).length;
  const flaggedCount = results.filter((r) => r.flag === 'high' || r.flag === 'low').length;

  return (
    <div className="page-container portal-page portal-print-area">
      <div className="detail-header-card portal-header">
        <div className="header-meta">
          <div className="patient-avatar-large" aria-hidden="true">{initials}</div>
          <div className="header-text-block">
            <p className="portal-eyebrow">My Lab Results</p>
            <h1 className="patient-full-name">{fullName}</h1>
            <p className="patient-sub-meta">
              Date of birth: {formatPlainDate(profile?.date_of_birth)}
              <span className="portal-print-only"> · Printed {formatDate(new Date())}</span>
            </p>
          </div>
        </div>
        <div className="header-actions-group portal-no-print">
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            Print report
          </button>
        </div>
      </div>

      <div className="portal-summary portal-no-print">
        <div className="portal-stat">
          <span className="portal-stat-value">{results.length}</span>
          <span className="portal-stat-label">Total tests</span>
        </div>
        <div className="portal-stat">
          <span className="portal-stat-value">{releasedCount}</span>
          <span className="portal-stat-label">Results released</span>
        </div>
        <div className="portal-stat">
          <span className="portal-stat-value">{results.length - releasedCount}</span>
          <span className="portal-stat-label">In progress</span>
        </div>
        <div className="portal-stat">
          <span className="portal-stat-value">{flaggedCount}</span>
          <span className="portal-stat-label">Outside normal range</span>
        </div>
      </div>

      <p className="portal-note">
        Results appear here after they have been reviewed by the laboratory. If you have questions about
        a result, contact the physician who ordered the test.
      </p>

      <div className="portal-filters portal-no-print" role="search">
        <label className="portal-filter">
          <span className="form-label">Search tests</span>
          <input
            type="search"
            className="form-input"
            placeholder="e.g. Glucose"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label className="portal-filter">
          <span className="form-label">Status</span>
          <select className="form-input" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            {STATUS_FILTERS.map((s) => (
              <option key={s.id} value={s.id}>{s.label}</option>
            ))}
          </select>
        </label>
        <label className="portal-filter">
          <span className="form-label">From</span>
          <input type="date" className="form-input" value={fromDate} max={toDate || undefined} onChange={(e) => setFromDate(e.target.value)} />
        </label>
        <label className="portal-filter">
          <span className="form-label">To</span>
          <input type="date" className="form-input" value={toDate} min={fromDate || undefined} onChange={(e) => setToDate(e.target.value)} />
        </label>
        {hasFilters && (
          <button type="button" className="btn btn-secondary portal-clear" onClick={clearFilters}>
            Clear filters
          </button>
        )}
      </div>

      <div className="table-card portal-table-card">
        {results.length === 0 ? (
          <div className="portal-empty">
            <h3>No results yet</h3>
            <p>When the laboratory receives a test for you, it will appear here.</p>
          </div>
        ) : filtered.length === 0 ? (
          <div className="portal-empty">
            <h3>No results match your filters</h3>
            <button type="button" className="btn btn-secondary portal-no-print" onClick={clearFilters}>
              Clear filters
            </button>
          </div>
        ) : (
          <table className="portal-table">
            <caption className="portal-sr-only">
              Your lab results, {filtered.length} shown{hasFilters ? ' (filtered)' : ''}
            </caption>
            <thead>
              <tr>
                <th scope="col">Collected</th>
                <th scope="col">Test</th>
                <th scope="col">Result</th>
                <th scope="col">Normal range</th>
                <th scope="col">Flag</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr
                  key={r.id}
                  className={`portal-row${r.flag === 'high' || r.flag === 'low' ? ' portal-row-flagged' : ''}`}
                  onClick={() => navigate(`/portal/results/${r.id}`)}
                >
                  <td>{formatDate(r.collection_datetime)}</td>
                  <td>
                    <Link to={`/portal/results/${r.id}`} className="portal-test-link" onClick={(e) => e.stopPropagation()}>
                      {r.test_name}
                    </Link>
                  </td>
                  <td className="portal-value">{formatResultValue(r) ?? <span className="portal-muted">—</span>}</td>
                  <td>{formatReferenceRange(r)}</td>
                  <td><FlagBadge flag={r.flag} /></td>
                  <td><StatusBadge released={r.released} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {trendOptions.length > 0 && (
        <section className="portal-trend portal-no-print" aria-labelledby="portal-trend-title">
          <div className="portal-trend-header">
            <div>
              <h2 id="portal-trend-title" className="portal-section-title">
                {selectedTrend} over time
              </h2>
              <p className="portal-muted">Released results only. The shaded band is the normal range.</p>
            </div>
            {trendOptions.length > 1 && (
              <label className="portal-filter">
                <span className="form-label">Test</span>
                <select className="form-input" value={selectedTrend} onChange={(e) => setTrendTest(e.target.value)}>
                  {trendOptions.map((name) => (
                    <option key={name} value={name}>{name}</option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <ResultTrendChart results={trendResults} />
        </section>
      )}
    </div>
  );
}
