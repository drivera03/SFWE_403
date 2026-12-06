import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { apiErrorMessage } from '../services/tests';
import {
  formatDate,
  formatPlainDate,
  formatReferenceRange,
  formatResultValue,
} from '../services/portal';
import {
  getProviderPatients,
  getProviderProfile,
  getProviderTests,
  isAbnormal,
  REPORT_STATUS_LABELS,
} from '../services/provider';
import { FlagBadge } from './PatientPortal';
import ResultTrendChart from '../components/ResultTrendChart';
import '../styles/portal.css';
import '../styles/provider.css';

const STATUS_FILTERS = [
  { id: 'all', label: 'All statuses' },
  { id: 'final', label: 'Final' },
  { id: 'preliminary', label: 'Preliminary' },
  { id: 'pending', label: 'Pending' },
];

// Compare dates as yyyy-mm-dd in local time, to match <input type="date">.
const localDay = (value) => {
  const d = new Date(value);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

export function ReportStatusBadge({ status }) {
  return (
    <span className={`status-pill report-status-${status}`}>
      {REPORT_STATUS_LABELS[status] || status}
    </span>
  );
}

export function ResultFlags({ test }) {
  return (
    <span className="provider-flags">
      {test.is_critical && <span className="critical-pill" title={test.critical_reason || undefined}>Critical</span>}
      <FlagBadge flag={test.flag} />
    </span>
  );
}

const patientLabel = (p) => p?.name || `Patient #${p?.id}`;

export default function ProviderDashboard() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedPatientId = searchParams.get('patient') ? Number(searchParams.get('patient')) : null;

  const [profile, setProfile] = useState(null);
  const [patients, setPatients] = useState([]);
  const [tests, setTests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const [patientQuery, setPatientQuery] = useState('');
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [abnormalOnly, setAbnormalOnly] = useState(false);
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [trendTest, setTrendTest] = useState('');

  useEffect(() => {
    let ignore = false;
    Promise.all([getProviderProfile(), getProviderPatients(), getProviderTests()])
      .then(([p, pts, t]) => {
        if (ignore) return;
        setProfile(p);
        setPatients(pts);
        setTests(t);
        setError('');
      })
      .catch((err) => {
        if (!ignore) setError(apiErrorMessage(err, "Unable to load your patients' tests."));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [reloadKey]);

  // An id that isn't one of this physician's patients falls back to "All patients".
  const selectedPatientId = useMemo(
    () => (patients.some((p) => p.id === requestedPatientId) ? requestedPatientId : null),
    [patients, requestedPatientId],
  );
  const selectedPatient = patients.find((p) => p.id === selectedPatientId) || null;

  const selectPatient = (id) => {
    const next = new URLSearchParams(searchParams);
    if (id == null) next.delete('patient');
    else next.set('patient', String(id));
    setSearchParams(next, { replace: true });
    setTrendTest('');
  };

  const visiblePatients = useMemo(() => {
    const q = patientQuery.trim().toLowerCase();
    return q ? patients.filter((p) => patientLabel(p).toLowerCase().includes(q)) : patients;
  }, [patients, patientQuery]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tests.filter((t) => {
      if (selectedPatientId != null && t.patient.id !== selectedPatientId) return false;
      if (q && !t.test_name.toLowerCase().includes(q) && !patientLabel(t.patient).toLowerCase().includes(q)
        && !t.report_id.toLowerCase().includes(q)) return false;
      if (statusFilter !== 'all' && t.report_status !== statusFilter) return false;
      if (abnormalOnly && !isAbnormal(t) && !t.is_critical) return false;
      const day = localDay(t.collection_datetime);
      if (fromDate && day < fromDate) return false;
      if (toDate && day > toDate) return false;
      return true;
    });
  }, [tests, selectedPatientId, query, statusFilter, abnormalOnly, fromDate, toDate]);

  // Trends only make sense within one patient: tests with 2+ numeric results.
  const patientTests = useMemo(
    () => (selectedPatientId == null ? [] : tests.filter((t) => t.patient.id === selectedPatientId)),
    [tests, selectedPatientId],
  );
  const trendOptions = useMemo(() => {
    const counts = {};
    patientTests.forEach((t) => {
      if (t.released && t.result_numeric != null) counts[t.test_name] = (counts[t.test_name] || 0) + 1;
    });
    return Object.keys(counts).filter((name) => counts[name] >= 2).sort();
  }, [patientTests]);
  const selectedTrend = trendOptions.includes(trendTest) ? trendTest : trendOptions[0] || '';
  const trendResults = useMemo(
    () => patientTests.filter((t) => t.test_name === selectedTrend),
    [patientTests, selectedTrend],
  );

  const hasFilters = query || statusFilter !== 'all' || abnormalOnly || fromDate || toDate;
  const clearFilters = () => {
    setQuery('');
    setStatusFilter('all');
    setAbnormalOnly(false);
    setFromDate('');
    setToDate('');
  };

  if (loading) {
    return (
      <div className="page-container">
        <div className="loading-card">
          <div className="spinner-large" />
          <p className="loading-text">Loading your patients&apos; tests...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="page-container">
        <div className="error-card">
          <h2 className="error-title">Unable to Load Tests</h2>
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

  const showPatientColumn = selectedPatientId == null;

  return (
    <div className="page-container portal-page provider-page portal-print-area">
      <div className="detail-header-card portal-header">
        <div className="header-meta">
          <div className="header-text-block">
            <p className="portal-eyebrow">My Patients&apos; Tests</p>
            <h1 className="patient-full-name">{profile?.name}</h1>
            <p className="patient-sub-meta">
              {selectedPatient
                ? <>Showing {patientLabel(selectedPatient)} · DOB {formatPlainDate(selectedPatient.date_of_birth)}</>
                : <>All patients</>}
              <span className="portal-print-only"> · Printed {formatDate(new Date())}</span>
            </p>
          </div>
        </div>
        <div className="header-actions-group portal-no-print">
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            Print
          </button>
        </div>
      </div>

      <div className="portal-summary portal-no-print">
        <div className="portal-stat">
          <span className="portal-stat-value">{profile?.patient_count ?? 0}</span>
          <span className="portal-stat-label">Patients</span>
        </div>
        <div className={`portal-stat${profile?.critical_count ? ' provider-stat-critical' : ''}`}>
          <span className="portal-stat-value">{profile?.critical_count ?? 0}</span>
          <span className="portal-stat-label">Critical results</span>
        </div>
        <div className="portal-stat">
          <span className="portal-stat-value">{profile?.abnormal_count ?? 0}</span>
          <span className="portal-stat-label">Outside reference range</span>
        </div>
        <div className="portal-stat">
          <span className="portal-stat-value">{profile?.preliminary_count ?? 0}</span>
          <span className="portal-stat-label">Preliminary</span>
        </div>
        <div className="portal-stat">
          <span className="portal-stat-value">{profile?.pending_count ?? 0}</span>
          <span className="portal-stat-label">Awaiting result</span>
        </div>
      </div>

      <p className="portal-note">
        <strong>Preliminary</strong> results come from the analyzer and have not yet been validated by a
        pathologist. <strong>Final</strong> results have been validated and are visible to the patient.
      </p>

      <div className="provider-layout">
        <aside className="provider-roster portal-no-print" aria-label="Patients">
          <div className="provider-roster-header">
            <h2 className="portal-section-title">Patients</h2>
            <input
              type="search"
              className="form-input"
              placeholder="Find patient"
              aria-label="Find patient"
              value={patientQuery}
              onChange={(e) => setPatientQuery(e.target.value)}
            />
          </div>
          <ul className="provider-roster-list">
            <li>
              <button
                type="button"
                className={`provider-roster-item${selectedPatientId == null ? ' is-active' : ''}`}
                aria-pressed={selectedPatientId == null}
                onClick={() => selectPatient(null)}
              >
                <span className="provider-roster-name">All patients</span>
                <span className="portal-muted">{tests.length} tests</span>
              </button>
            </li>
            {visiblePatients.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  className={`provider-roster-item${p.id === selectedPatientId ? ' is-active' : ''}`}
                  aria-pressed={p.id === selectedPatientId}
                  onClick={() => selectPatient(p.id)}
                >
                  <span className="provider-roster-name">
                    {patientLabel(p)}
                    {p.critical_count > 0 && <span className="critical-pill">Critical</span>}
                  </span>
                  <span className="portal-muted">
                    DOB {formatPlainDate(p.date_of_birth)}{p.sex ? ` · ${p.sex}` : ''}
                  </span>
                  <span className="provider-roster-counts">
                    {p.test_count} test{p.test_count !== 1 ? 's' : ''}
                    {p.abnormal_count > 0 && <> · <span className="provider-count-abnormal">{p.abnormal_count} abnormal</span></>}
                    {p.pending_count > 0 && <> · {p.pending_count} pending</>}
                  </span>
                </button>
              </li>
            ))}
            {visiblePatients.length === 0 && <li className="portal-muted provider-roster-empty">No matching patients</li>}
          </ul>
        </aside>

        <div className="provider-main">
          <div className="portal-filters portal-no-print" role="search">
            <label className="portal-filter">
              <span className="form-label">Search</span>
              <input
                type="search"
                className="form-input"
                placeholder={showPatientColumn ? 'Test, patient, or report ID' : 'Test or report ID'}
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
            <label className="provider-checkbox">
              <input type="checkbox" checked={abnormalOnly} onChange={(e) => setAbnormalOnly(e.target.checked)} />
              Abnormal only
            </label>
            {hasFilters && (
              <button type="button" className="btn btn-secondary portal-clear" onClick={clearFilters}>
                Clear filters
              </button>
            )}
          </div>

          <div className="table-card portal-table-card">
            {tests.length === 0 ? (
              <div className="portal-empty">
                <h3>No tests yet</h3>
                <p>
                  Once you order a test for a patient, it appears here once the lab receives the
                  sample, along with that patient&apos;s other tests.
                </p>
              </div>
            ) : filtered.length === 0 ? (
              <div className="portal-empty">
                <h3>No tests match</h3>
                {hasFilters && (
                  <button type="button" className="btn btn-secondary portal-no-print" onClick={clearFilters}>
                    Clear filters
                  </button>
                )}
              </div>
            ) : (
              <table className="portal-table">
                <caption className="portal-sr-only">
                  Tests for your patients, {filtered.length} shown{hasFilters ? ' (filtered)' : ''}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Collected</th>
                    {showPatientColumn && <th scope="col">Patient</th>}
                    <th scope="col">Test</th>
                    <th scope="col">Result</th>
                    <th scope="col">Reference range</th>
                    <th scope="col">Flag</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((t) => (
                    <tr
                      key={t.id}
                      className={`portal-row${isAbnormal(t) ? ' portal-row-flagged' : ''}${t.is_critical ? ' provider-row-critical' : ''}`}
                      onClick={() => navigate(`/provider/tests/${t.id}`)}
                    >
                      <td>{formatDate(t.collection_datetime)}</td>
                      {showPatientColumn && <td>{patientLabel(t.patient)}</td>}
                      <td>
                        <Link to={`/provider/tests/${t.id}`} className="portal-test-link" onClick={(e) => e.stopPropagation()}>
                          {t.test_name}
                        </Link>
                        <div className="portal-muted provider-report-id">{t.report_id}</div>
                        {!t.ordered_by_me && (
                          <div className="portal-muted provider-ordered-by">
                            Ordered by {t.physician_name || 'another physician'}
                          </div>
                        )}
                      </td>
                      <td className="portal-value">{formatResultValue(t) ?? <span className="portal-muted">—</span>}</td>
                      <td>{formatReferenceRange(t)}</td>
                      <td><ResultFlags test={t} /></td>
                      <td><ReportStatusBadge status={t.report_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          {selectedPatient && trendOptions.length > 0 && (
            <section className="portal-trend portal-no-print" aria-labelledby="provider-trend-title">
              <div className="portal-trend-header">
                <div>
                  <h2 id="provider-trend-title" className="portal-section-title">
                    {selectedTrend} over time
                  </h2>
                  <p className="portal-muted">
                    {patientLabel(selectedPatient)}. Preliminary and final results. The shaded band is the reference range.
                  </p>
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
      </div>
    </div>
  );
}
