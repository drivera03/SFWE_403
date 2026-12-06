import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { apiErrorMessage } from '../services/tests';
import {
  formatDate,
  formatDateTime,
  formatPlainDate,
  formatReferenceRange,
  formatResultValue,
} from '../services/portal';
import { getProviderTest, getProviderTests, isAbnormal, SAMPLE_LABELS } from '../services/provider';
import { ReportStatusBadge, ResultFlags } from './ProviderDashboard';
import ResultTrendChart from '../components/ResultTrendChart';
import '../styles/portal.css';
import '../styles/provider.css';

export default function ProviderTestDetail() {
  const { testId } = useParams();
  const [test, setTest] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notFound, setNotFound] = useState(false);

  // Reset when the route switches to a different test, so the previous test
  // isn't shown while the new one loads.
  const [loadedFor, setLoadedFor] = useState(testId);
  if (loadedFor !== testId) {
    setLoadedFor(testId);
    setTest(null);
    setHistory([]);
    setLoading(true);
    setError('');
    setNotFound(false);
  }

  useEffect(() => {
    let ignore = false;
    getProviderTest(testId)
      .then(async (data) => {
        if (ignore) return;
        setTest(data);
        // Same test for the same patient, from any ordering physician. A failure
        // here only hides the history section.
        const related = await getProviderTests(data.patient.id).catch(() => []);
        if (!ignore) setHistory(related.filter((t) => t.test_name === data.test_name));
      })
      .catch((err) => {
        if (ignore) return;
        if (err.response?.status === 404) setNotFound(true);
        else setError(apiErrorMessage(err, 'Unable to load this test.'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [testId]);

  const chartable = useMemo(
    () => history.filter((t) => t.released && t.result_numeric != null),
    [history],
  );

  const patientName = test?.patient?.name || (test ? `Patient #${test.patient.id}` : '');

  const breadcrumb = (
    <div className="breadcrumb-bar portal-no-print">
      <Link to="/provider" className="breadcrumb-link">My Patients&apos; Tests</Link>
      {test && (
        <>
          <span className="breadcrumb-separator">/</span>
          <Link to={`/provider?patient=${test.patient.id}`} className="breadcrumb-link">{patientName}</Link>
        </>
      )}
      <span className="breadcrumb-separator">/</span>
      <span className="breadcrumb-current">{test?.test_name || 'Test'}</span>
    </div>
  );

  if (loading) {
    return (
      <div className="page-container">
        <div className="loading-card">
          <div className="spinner-large" />
          <p className="loading-text">Loading test...</p>
        </div>
      </div>
    );
  }

  if (notFound || error) {
    return (
      <div className="page-container">
        {breadcrumb}
        <div className="error-card">
          <h2 className="error-title">{notFound ? 'Test not found' : 'Unable to Load Test'}</h2>
          <p className="error-desc">
            {notFound ? 'This test does not exist or is not for one of your patients.' : error}
          </p>
          <Link to="/provider" className="btn btn-primary">Back to my patients&apos; tests</Link>
        </div>
      </div>
    );
  }

  const value = formatResultValue(test);
  const outOfRange = isAbnormal(test);

  return (
    <div className="page-container portal-page provider-page portal-print-area">
      {breadcrumb}

      <div className="portal-detail-card">
        <div className="portal-detail-header">
          <div>
            <p className="portal-eyebrow">Report {test.report_id}</p>
            <h1 className="patient-full-name">{test.test_name}</h1>
            <p className="patient-sub-meta">
              {patientName} · DOB {formatPlainDate(test.patient.date_of_birth)}
              {test.patient.sex ? ` · ${test.patient.sex}` : ''}
            </p>
          </div>
          <div className="portal-detail-badges">
            <ReportStatusBadge status={test.report_status} />
            {test.released && <ResultFlags test={test} />}
          </div>
        </div>

        {test.released ? (
          <div className={`portal-result-hero${outOfRange || test.is_critical ? ' portal-result-hero-flagged' : ''}`}>
            <span className="portal-result-label">
              {test.report_status === 'preliminary' ? 'Preliminary result' : 'Final result'}
            </span>
            <span className="portal-result-value">{value ?? '—'}</span>
            <span className="portal-result-range">Reference range: {formatReferenceRange(test)}</span>
          </div>
        ) : (
          <div className="portal-result-hero portal-result-pending">
            <span className="portal-result-label">Awaiting result</span>
            <span className="portal-result-range">
              The sample has been received; the laboratory has not reported a result yet.
            </span>
          </div>
        )}

        {test.is_critical && (
          <div className="portal-callout" role="alert">
            <strong>Critical result.</strong> {test.critical_reason || 'This value is outside the critical limits.'}
          </div>
        )}
        {test.report_status === 'preliminary' && (
          <div className="portal-callout portal-callout-soft">
            This result has not yet been validated by a pathologist and may change. It is not yet visible to the
            patient.
          </div>
        )}

        <dl className="portal-detail-grid">
          <div>
            <dt>Patient</dt>
            <dd>{patientName}</dd>
          </div>
          <div>
            <dt>Ordering physician</dt>
            <dd>{test.physician_name || '—'}{test.ordered_by_me && ' (you)'}</dd>
          </div>
          <div>
            <dt>Sample</dt>
            <dd>{SAMPLE_LABELS[test.sample_type] || test.sample_type} · {test.sample_id}</dd>
          </div>
          <div>
            <dt>Instrument</dt>
            <dd>{test.instrument_name || '—'}</dd>
          </div>
          <div>
            <dt>Collected</dt>
            <dd>{formatDateTime(test.collection_datetime)}</dd>
          </div>
          <div>
            <dt>Result received</dt>
            <dd>{formatDateTime(test.results_received_datetime)}</dd>
          </div>
        </dl>

        <div className="portal-detail-actions portal-no-print">
          <Link to={`/provider?patient=${test.patient.id}`} className="btn btn-secondary">
            All tests for {patientName}
          </Link>
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            Print
          </button>
        </div>
        <p className="portal-print-only portal-muted">Printed {formatDate(new Date())}</p>
      </div>

      {history.length > 1 && (
        <section className="portal-trend" aria-labelledby="provider-history-title">
          <h2 id="provider-history-title" className="portal-section-title">
            {test.test_name} history for {patientName}
          </h2>
          {chartable.length >= 2 && (
            <div className="portal-no-print">
              <p className="portal-muted">The shaded band is the reference range.</p>
              <ResultTrendChart results={chartable} />
            </div>
          )}
          <table className="portal-table provider-history-table">
            <thead>
              <tr>
                <th scope="col">Collected</th>
                <th scope="col">Result</th>
                <th scope="col">Flag</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.id} className={h.id === test.id ? 'provider-row-current' : undefined}>
                  <td>
                    {h.id === test.id ? (
                      <>{formatDate(h.collection_datetime)} <span className="portal-muted">(this test)</span></>
                    ) : (
                      <Link to={`/provider/tests/${h.id}`} className="portal-test-link">
                        {formatDate(h.collection_datetime)}
                      </Link>
                    )}
                  </td>
                  <td className="portal-value">{formatResultValue(h) ?? <span className="portal-muted">—</span>}</td>
                  <td><ResultFlags test={h} /></td>
                  <td><ReportStatusBadge status={h.report_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
