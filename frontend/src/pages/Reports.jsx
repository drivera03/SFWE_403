import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { downloadComplianceReport, getReportAuditSummary } from '../services/reports';
import { apiErrorMessage } from '../services/tests';
import '../styles/reports.css';

function recentRange(days) {
  const end = new Date();
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - days + 1);
  return { start_date: start.toISOString().slice(0, 10), end_date: end.toISOString().slice(0, 10) };
}

export default function Reports() {
  const { currentUser } = useAuth();
  const isManager = ['lab_manager', 'manager'].includes(currentUser?.role?.toLowerCase());
  const [range, setRange] = useState(() => recentRange(30));
  const [draft, setDraft] = useState(range);
  const [summary, setSummary] = useState({ key: '', total: null, error: '' });
  const [downloading, setDownloading] = useState(false);
  const [downloadStatus, setDownloadStatus] = useState({ error: '', message: '' });
  const [refresh, setRefresh] = useState(0);
  const key = JSON.stringify([range, refresh]);
  const invalid = Boolean(draft.start_date && draft.end_date && draft.start_date > draft.end_date);
  const dirty = draft.start_date !== range.start_date || draft.end_date !== range.end_date;
  const loading = summary.key !== key;

  useEffect(() => {
    if (!isManager) return;
    const controller = new AbortController();
    getReportAuditSummary(range, controller.signal)
      .then((total) => {
        if (!controller.signal.aborted) setSummary({ key, total, error: '' });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setSummary({ key, total: null, error: apiErrorMessage(error, 'Unable to load audit summary.') });
      });
    return () => controller.abort();
  }, [isManager, range, key]);

  function apply(event) {
    event.preventDefault();
    if (invalid) return;
    setRange({ ...draft });
    setRefresh((value) => value + 1);
    setDownloadStatus({ error: '', message: '' });
  }

  async function download() {
    setDownloading(true);
    setDownloadStatus({ error: '', message: '' });
    try {
      await downloadComplianceReport(range);
      setDownloadStatus({ error: '', message: 'CSV download started. An empty report contains column headers only.' });
    } catch (error) {
      setDownloadStatus({ error: apiErrorMessage(error, 'Unable to download compliance report.'), message: '' });
    } finally {
      setDownloading(false);
    }
  }

  if (!isManager) return <main className="reports-page"><h1>Reports</h1><p role="alert">Only lab managers can access reports.</p><Link to="/patients">Back to patients</Link></main>;

  return (
    <main className="reports-page">
      <header><p className="reports-eyebrow">LAB MANAGEMENT</p><h1>Reports</h1><p>Export laboratory results and review activity for a selected period.</p></header>
      <section className="reports-panel" aria-labelledby="report-filters-title">
        <h2 id="report-filters-title">Date range</h2>
        <p id="report-date-help">Inclusive UTC calendar days. Leave either date blank for an open range.</p>
        <form onSubmit={apply}>
          <div className="reports-filter-row">
            <label htmlFor="report-start">Start date<input id="report-start" type="date" max="9999-12-30" value={draft.start_date} onChange={(e) => setDraft({ ...draft, start_date: e.target.value })} aria-describedby="report-date-help report-range-error" aria-invalid={invalid} /></label>
            <label htmlFor="report-end">End date<input id="report-end" type="date" max="9999-12-30" value={draft.end_date} onChange={(e) => setDraft({ ...draft, end_date: e.target.value })} aria-describedby="report-date-help report-range-error" aria-invalid={invalid} /></label>
            <button className="reports-primary" type="submit" disabled={invalid || downloading}>Apply filters</button>
          </div>
          <div className="reports-presets" aria-label="Date range presets">
            {[7, 30].map((days) => <button key={days} type="button" onClick={() => setDraft(recentRange(days))}>Last {days} days</button>)}
            <button type="button" onClick={() => setDraft({ start_date: '', end_date: '' })}>All time</button>
          </div>
          <p id="report-range-error" role={invalid ? 'alert' : undefined}>{invalid ? 'Start date must be on or before end date.' : dirty ? 'Apply filters to update the report period.' : ''}</p>
        </form>
      </section>
      <p className="reports-period" aria-live="polite">Applied period: <strong>{range.start_date || 'Beginning'} → {range.end_date || 'Latest'}</strong> (UTC)</p>
      <div className="reports-grid">
        <section className="reports-panel" aria-labelledby="compliance-title">
          <span className="reports-badge">CSV EXPORT</span><h2 id="compliance-title">Compliance report</h2>
          <p>Patient, specimen, and result details for completed and validated tests. Filtered by report date.</p>
          <p className="reports-note">CDC-style project format. Agency submission requirements may differ.</p>
          <button className="reports-primary" onClick={download} disabled={downloading || dirty || invalid} aria-busy={downloading}>{downloading ? 'Preparing CSV…' : 'Download compliance CSV'}</button>
          {downloadStatus.error && <p role="alert" className="reports-error">{downloadStatus.error}</p>}
          <p role="status">{downloadStatus.message}</p>
        </section>
        <section className="reports-panel" aria-labelledby="audit-summary-title" aria-busy={loading}>
          <span className="reports-badge">ACTIVITY OVERVIEW</span><h2 id="audit-summary-title">Audit trail</h2>
          <p>Recorded actions during the applied period, filtered by activity timestamp.</p>
          <div aria-live="polite">
            {loading ? <p>Loading audit summary…</p> : summary.error ? <><p role="alert" className="reports-error">{summary.error}</p><button onClick={() => setRefresh((value) => value + 1)}>Retry</button></> : <><p className="reports-count">{summary.total.toLocaleString()}</p><p>{summary.total === 0 ? 'No audit entries in this period.' : 'Audit entries in this period'}</p></>}
          </div>
          <Link className="reports-link" to="/activity-logs">Open activity logs →</Link>
          <p className="reports-note">Activity logs have their own filters.</p>
        </section>
      </div>
    </main>
  );
}
