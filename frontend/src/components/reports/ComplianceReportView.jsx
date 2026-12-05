import { useEffect, useState } from 'react';
import { downloadComplianceReport, getComplianceReportPreview } from '../../services/reports';
import { apiErrorMessage } from '../../services/tests';

export default function ComplianceReportView({ range, refreshTick = 0, dirty = false, invalid = false }) {
  const [reload, setReload] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const [downloadStatus, setDownloadStatus] = useState({ error: '', message: '' });
  const [copied, setCopied] = useState(false);

  const requestKey = JSON.stringify([range, refreshTick, reload]);
  const [preview, setPreview] = useState({
    key: '',
    headers: [],
    records: [],
    rawCsv: '',
    error: '',
  });

  const loading = preview.key !== requestKey;

  useEffect(() => {
    const controller = new AbortController();
    getComplianceReportPreview(range, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setPreview({
            key: requestKey,
            headers: res.headers,
            records: res.records,
            rawCsv: res.rawCsv,
            error: '',
          });
        }
      })
      .catch((err) => {
        if (controller.signal.aborted || err.code === 'ERR_CANCELED') return;
        setPreview({
          key: requestKey,
          headers: [],
          records: [],
          rawCsv: '',
          error: apiErrorMessage(err, 'Unable to load compliance export preview.'),
        });
      });
    return () => controller.abort();
  }, [range, requestKey]);

  const handleDownload = async () => {
    setDownloading(true);
    setDownloadStatus({ error: '', message: '' });
    try {
      await downloadComplianceReport(range);
      setDownloadStatus({
        error: '',
        message: 'CSV download started. An empty report contains column headers only.',
      });
    } catch (error) {
      setDownloadStatus({
        error: apiErrorMessage(error, 'Unable to download compliance report.'),
        message: '',
      });
    } finally {
      setDownloading(false);
    }
  };

  const handleCopyCsv = async () => {
    if (!preview.rawCsv) return;
    try {
      await navigator.clipboard.writeText(preview.rawCsv);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* Clipboard permission unavailable */
    }
  };

  const criticalCount = preview.records.filter(
    (r) => String(r.is_critical).toLowerCase() === 'true'
  ).length;
  const validatedCount = preview.records.filter((r) => r.status === 'validated').length;
  const uniquePatients = new Set(preview.records.map((r) => r.patient_id).filter(Boolean)).size;

  const previewRows = preview.records.slice(0, 50);

  return (
    <div className="reports-view-stack" id="compliance-report-view">
      <div className="reports-section-header">
        <div>
          <span className="reports-badge">SXFT5-225 • COMPLIANCE CSV EXPORT</span>
          <h2>Compliance Report Export (CDC-Style Format)</h2>
          <p className="reports-note">
            Includes completed and validated test results filtered by <strong>report date</strong> (UTC).
            Project-defined 21-column CSV format; agency submission specifications may differ.
          </p>
        </div>
        <div className="reports-header-actions">
          <button
            type="button"
            onClick={handleCopyCsv}
            disabled={loading || !preview.rawCsv}
          >
            {copied ? '✓ Copied CSV' : 'Copy CSV'}
          </button>
          <button
            type="button"
            className="reports-primary"
            onClick={handleDownload}
            disabled={downloading || dirty || invalid}
            aria-busy={downloading}
          >
            {downloading ? 'Preparing CSV…' : 'Download compliance CSV'}
          </button>
        </div>
      </div>

      {downloadStatus.error && <p role="alert" className="reports-error">{downloadStatus.error}</p>}
      {downloadStatus.message && <p role="status" className="reports-success-msg">{downloadStatus.message}</p>}

      {loading ? (
        <section className="reports-panel" aria-busy="true">
          <p className="reports-loading-text">Loading export preview…</p>
        </section>
      ) : preview.error ? (
        <section className="reports-panel">
          <p role="alert" className="reports-error">{preview.error}</p>
          <button type="button" onClick={() => setReload((n) => n + 1)}>Retry</button>
        </section>
      ) : (
        <>
          <div className="reports-kpi-grid">
            <article className="reports-kpi-card reports-kpi-accent">
              <span className="reports-kpi-label">Exportable Records</span>
              <strong className="reports-kpi-value">{preview.records.length}</strong>
              <span className="reports-kpi-sub">Completed or validated results</span>
            </article>
            <article className="reports-kpi-card">
              <span className="reports-kpi-label">Unique Patients</span>
              <strong className="reports-kpi-value">{uniquePatients}</strong>
              <span className="reports-kpi-sub">Included in CSV export</span>
            </article>
            <article className="reports-kpi-card">
              <span className="reports-kpi-label">Validated Results</span>
              <strong className="reports-kpi-value reports-text-success">{validatedCount}</strong>
              <span className="reports-kpi-sub">
                {preview.records.length - validatedCount} completed (pending validation)
              </span>
            </article>
            <article className="reports-kpi-card">
              <span className="reports-kpi-label">Critical Results</span>
              <strong className={`reports-kpi-value ${criticalCount > 0 ? 'reports-text-danger' : ''}`}>
                {criticalCount}
              </strong>
              <span className="reports-kpi-sub">Flagged is_critical = True</span>
            </article>
          </div>

          <section className="reports-panel" aria-labelledby="comp-preview-title">
            <div className="reports-subpanel-head">
              <div>
                <h3 id="comp-preview-title">CSV Export Preview</h3>
                <p className="reports-note">
                  {preview.records.length > 50
                    ? `Previewing first 50 of ${preview.records.length} records. Download the CSV for the full dataset.`
                    : `${preview.records.length} record${preview.records.length === 1 ? '' : 's'} ready to export (${preview.headers.length} columns).`}
                </p>
              </div>
            </div>

            {preview.records.length === 0 ? (
              <p className="reports-empty">
                No completed or validated tests found in this date range. Downloading will export the 21 column headers only.
              </p>
            ) : (
              <div className="reports-table-wrap">
                <table className="reports-table">
                  <thead>
                    <tr>
                      <th>Report ID</th>
                      <th>Patient</th>
                      <th>DOB / Sex</th>
                      <th>Sample ID</th>
                      <th>Test Name</th>
                      <th>Result</th>
                      <th>Status</th>
                      <th>Critical</th>
                      <th>Physician</th>
                      <th>Report Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {previewRows.map((r, idx) => {
                      const isCritical = String(r.is_critical).toLowerCase() === 'true';
                      const resultVal = r.result_numeric || r.result_text || '—';
                      return (
                        <tr key={`${r.report_id}-${r.sample_id}-${idx}`}>
                          <td><code>{r.report_id}</code></td>
                          <td>
                            <strong>{[r.patient_first_name, r.patient_last_name].filter(Boolean).join(' ') || `ID #${r.patient_id}`}</strong>
                          </td>
                          <td>
                            {[r.patient_date_of_birth, r.patient_sex].filter(Boolean).join(' • ') || '—'}
                          </td>
                          <td><code>{r.sample_id}</code></td>
                          <td>{r.test_name}</td>
                          <td>
                            <strong>{resultVal}</strong> {r.units}
                          </td>
                          <td>
                            <span className={`reports-pill ${r.status === 'validated' ? 'reports-pill-ok' : 'reports-pill-neutral'}`}>
                              {r.status}
                            </span>
                          </td>
                          <td>
                            {isCritical ? (
                              <span className="reports-pill reports-pill-danger">CRITICAL</span>
                            ) : (
                              <span className="reports-note">Normal</span>
                            )}
                          </td>
                          <td>{r.ordering_physician || '—'}</td>
                          <td>
                            {r.report_datetime ? new Date(r.report_datetime).toLocaleDateString() : '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
