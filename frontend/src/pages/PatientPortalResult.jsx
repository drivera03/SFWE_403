import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { apiErrorMessage } from '../services/tests';
import {
  formatDate,
  formatDateTime,
  formatReferenceRange,
  formatResultValue,
  getPortalResult,
} from '../services/portal';
import { FlagBadge, StatusBadge } from './PatientPortal';
import '../styles/portal.css';

const SAMPLE_LABELS = { blood: 'Blood', urine: 'Urine', tissue: 'Tissue', other: 'Other' };

export default function PatientPortalResult() {
  const { testId } = useParams();
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notFound, setNotFound] = useState(false);

  // Reset when the route switches to a different result, so the previous
  // result or error isn't shown while the new one loads.
  const [loadedFor, setLoadedFor] = useState(testId);
  if (loadedFor !== testId) {
    setLoadedFor(testId);
    setResult(null);
    setLoading(true);
    setError('');
    setNotFound(false);
  }

  useEffect(() => {
    let ignore = false;
    getPortalResult(testId)
      .then((data) => {
        if (!ignore) setResult(data);
      })
      .catch((err) => {
        if (ignore) return;
        if (err.response?.status === 404) setNotFound(true);
        else setError(apiErrorMessage(err, 'Unable to load this result.'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [testId]);

  const breadcrumb = (
    <div className="breadcrumb-bar portal-no-print">
      <Link to="/portal" className="breadcrumb-link">My Results</Link>
      <span className="breadcrumb-separator">/</span>
      <span className="breadcrumb-current">{result?.test_name || 'Result'}</span>
    </div>
  );

  if (loading) {
    return (
      <div className="page-container">
        <div className="loading-card">
          <div className="spinner-large" />
          <p className="loading-text">Loading result...</p>
        </div>
      </div>
    );
  }

  if (notFound || error) {
    return (
      <div className="page-container">
        {breadcrumb}
        <div className="error-card">
          <h2 className="error-title">{notFound ? 'Result not found' : 'Unable to Load Result'}</h2>
          <p className="error-desc">
            {notFound ? 'This result does not exist or is not part of your record.' : error}
          </p>
          <Link to="/portal" className="btn btn-primary">Back to my results</Link>
        </div>
      </div>
    );
  }

  const value = formatResultValue(result);
  const outOfRange = result.flag === 'high' || result.flag === 'low';

  return (
    <div className="page-container portal-page portal-print-area">
      {breadcrumb}

      <div className="portal-detail-card">
        <div className="portal-detail-header">
          <div>
            <p className="portal-eyebrow">Report {result.report_id}</p>
            <h1 className="patient-full-name">{result.test_name}</h1>
          </div>
          <div className="portal-detail-badges">
            <StatusBadge released={result.released} />
            {result.flag && <FlagBadge flag={result.flag} />}
          </div>
        </div>

        {result.released ? (
          <div className={`portal-result-hero${outOfRange ? ' portal-result-hero-flagged' : ''}`}>
            <span className="portal-result-label">Your result</span>
            <span className="portal-result-value">{value ?? '—'}</span>
            <span className="portal-result-range">Normal range: {formatReferenceRange(result)}</span>
          </div>
        ) : (
          <div className="portal-result-hero portal-result-pending">
            <span className="portal-result-label">Result in progress</span>
            <span className="portal-result-range">
              Your result will appear here once the laboratory has finished reviewing it.
            </span>
          </div>
        )}

        {result.released && result.is_critical && (
          <div className="portal-callout" role="alert">
            <strong>This result needs prompt attention.</strong> Please contact {result.physician_name || 'your physician'}{' '}
            as soon as possible to discuss it.
          </div>
        )}
        {result.released && !result.is_critical && outOfRange && (
          <div className="portal-callout portal-callout-soft">
            This result is outside the normal range. That is not always a cause for concern; your physician can
            explain what it means for you.
          </div>
        )}

        <dl className="portal-detail-grid">
          <div>
            <dt>Ordering physician</dt>
            <dd>{result.physician_name || '—'}</dd>
          </div>
          <div>
            <dt>Sample type</dt>
            <dd>{SAMPLE_LABELS[result.sample_type] || result.sample_type}</dd>
          </div>
          <div>
            <dt>Collected</dt>
            <dd>{formatDateTime(result.collection_datetime)}</dd>
          </div>
          <div>
            <dt>Result received</dt>
            <dd>{result.released ? formatDateTime(result.results_received_datetime) : '—'}</dd>
          </div>
        </dl>

        <div className="portal-detail-actions portal-no-print">
          <Link to="/portal" className="btn btn-secondary">Back to my results</Link>
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            Print this result
          </button>
        </div>
        <p className="portal-print-only portal-muted">Printed {formatDate(new Date())}</p>
      </div>
    </div>
  );
}
