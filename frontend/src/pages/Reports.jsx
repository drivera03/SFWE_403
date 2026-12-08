import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { downloadComplianceReport, getReportAuditSummary } from '../services/reports';
import { apiErrorMessage } from '../services/tests';
import FinancialReportView from '../components/reports/FinancialReportView';
import InventoryReportView from '../components/reports/InventoryReportView';
import OperationalReportView from '../components/reports/OperationalReportView';
import ComplianceReportView from '../components/reports/ComplianceReportView';
import AuditTrailView from '../components/reports/AuditTrailView';
import '../styles/reports.css';

function recentRange(days) {
  const end = new Date();
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - days + 1);
  return {
    start_date: start.toISOString().slice(0, 10),
    end_date: end.toISOString().slice(0, 10),
  };
}

// Roles allowed on each tab; mirrors the backend (FINANCIAL_ROLES and
// OPERATIONAL_ROLES in backend/app/routers/reports.py). ConOps 6.5.4 gives lab
// technicians the operational report.
const MANAGERS = ['lab_manager', 'manager'];
const REPORT_TABS = [
  { id: 'overview', label: 'Overview', path: '/reports', roles: MANAGERS },
  { id: 'financial', label: 'Financial', path: '/reports/financial', roles: [...MANAGERS, 'billing'] },
  { id: 'inventory', label: 'Inventory', path: '/reports/inventory', roles: MANAGERS },
  { id: 'operational', label: 'Operational', path: '/reports/operational',
    roles: [...MANAGERS, 'technician', 'lab_technician'] },
  { id: 'compliance', label: 'Compliance Export', path: '/reports/compliance', roles: MANAGERS },
  { id: 'audit', label: 'Audit Trail', path: '/reports/audit-trail', roles: MANAGERS },
];

export default function Reports({ initialTab = null }) {
  const { currentUser } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const role = currentUser?.role?.toLowerCase() || '';
  const isManager = MANAGERS.includes(role);
  const visibleTabs = REPORT_TABS.filter((tab) => tab.roles.includes(role));
  const canAccessReports = visibleTabs.length > 0;

  const queryTab = searchParams.get('tab');
  const resolvedTab =
    initialTab ||
    (REPORT_TABS.some((t) => t.id === queryTab) ? queryTab : null) ||
    (visibleTabs[0]?.id ?? 'overview');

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
    if (!isManager || resolvedTab !== 'overview') return;
    const controller = new AbortController();
    getReportAuditSummary(range, controller.signal)
      .then((total) => {
        if (!controller.signal.aborted) setSummary({ key, total, error: '' });
      })
      .catch((error) => {
        if (!controller.signal.aborted && error.code !== 'ERR_CANCELED') {
          setSummary({
            key,
            total: null,
            error: apiErrorMessage(error, 'Unable to load audit summary.'),
          });
        }
      });
    return () => controller.abort();
  }, [isManager, resolvedTab, range, key]);

  function apply(event) {
    event.preventDefault();
    if (invalid) return;
    setRange({ ...draft });
    setRefresh((value) => value + 1);
    setDownloadStatus({ error: '', message: '' });
  }

  function applyPreset(presetRange) {
    setDraft(presetRange);
    setRange(presetRange);
    setRefresh((value) => value + 1);
    setDownloadStatus({ error: '', message: '' });
  }

  async function download() {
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
  }

  if (!canAccessReports) {
    return (
      <main className="reports-page">
        <h1>Reports</h1>
        <p role="alert">
          Only lab managers, billing staff (financial report) and lab technicians (operational report) can
          access reports.
        </p>
        <Link to="/patients">Back to patients</Link>
      </main>
    );
  }

  const activeTabMeta = REPORT_TABS.find((t) => t.id === resolvedTab) || REPORT_TABS[0];
  const tabRestricted = !activeTabMeta.roles.includes(role);

  return (
    <main className="reports-page">
      <header>
        <p className="reports-eyebrow">LAB MANAGEMENT &amp; ANALYTICS</p>
        <h1>Reports &amp; Audit Trail</h1>
        <p>Analyze laboratory revenue, inventory usage, test turnaround, compliance exports, and system audit logs.</p>
      </header>

      {/* Report Navigation Tabs */}
      <nav className="reports-tabs" aria-label="Report views">
        {visibleTabs.map((tab) => {
          const isActive = resolvedTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              id={`report-tab-${tab.id}`}
              className={`reports-tab-btn ${isActive ? 'is-active' : ''}`}
              aria-current={isActive ? 'page' : undefined}
              onClick={() => navigate(tab.path)}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>

      {/* Shared Date Filter Panel */}
      <section className="reports-panel" aria-labelledby="report-filters-title">
        <h2 id="report-filters-title">Date range</h2>
        <p id="report-date-help">
          Inclusive UTC calendar days. Leave either date blank for an open range
          (Financial &amp; Inventory default to 2000-01-01 through today on open ranges).
        </p>
        <form onSubmit={apply}>
          <div className="reports-filter-row">
            <label htmlFor="report-start">
              Start date
              <input
                id="report-start"
                type="date"
                max="9999-12-30"
                value={draft.start_date}
                onChange={(e) => setDraft({ ...draft, start_date: e.target.value })}
                aria-describedby="report-date-help report-range-error"
                aria-invalid={invalid}
              />
            </label>
            <label htmlFor="report-end">
              End date
              <input
                id="report-end"
                type="date"
                max="9999-12-30"
                value={draft.end_date}
                onChange={(e) => setDraft({ ...draft, end_date: e.target.value })}
                aria-describedby="report-date-help report-range-error"
                aria-invalid={invalid}
              />
            </label>
            <button className="reports-primary" type="submit" disabled={invalid || downloading}>
              Apply filters
            </button>
          </div>
          <div className="reports-presets" aria-label="Date range presets">
            {[7, 30, 90].map((days) => (
              <button key={days} type="button" onClick={() => applyPreset(recentRange(days))}>
                Last {days} days
              </button>
            ))}
            <button type="button" onClick={() => applyPreset({ start_date: '', end_date: '' })}>
              All time
            </button>
          </div>
          <p id="report-range-error" role={invalid ? 'alert' : undefined}>
            {invalid
              ? 'Start date must be on or before end date.'
              : dirty
              ? 'Apply filters to update the report period.'
              : ''}
          </p>
        </form>
      </section>

      <p className="reports-period" aria-live="polite">
        Applied period: <strong>{range.start_date || 'Beginning'} → {range.end_date || 'Latest'}</strong> (UTC)
      </p>

      {tabRestricted ? (
        <section className="reports-panel">
          <h2>Access Restricted</h2>
          <p role="alert">
            You don&apos;t have access to the {activeTabMeta.label} report.
          </p>
          <button
            type="button"
            className="reports-primary"
            onClick={() => navigate(visibleTabs[0].path)}
          >
            Go to {visibleTabs[0].label} Report
          </button>
        </section>
      ) : resolvedTab === 'financial' ? (
        <FinancialReportView range={range} refreshTick={refresh} />
      ) : resolvedTab === 'inventory' ? (
        <InventoryReportView range={range} refreshTick={refresh} />
      ) : resolvedTab === 'operational' ? (
        <OperationalReportView range={range} refreshTick={refresh} />
      ) : resolvedTab === 'compliance' ? (
        <ComplianceReportView range={range} refreshTick={refresh} dirty={dirty} invalid={invalid} />
      ) : resolvedTab === 'audit' ? (
        <AuditTrailView range={range} refreshTick={refresh} />
      ) : (
        <div className="reports-grid">
          <section className="reports-panel" aria-labelledby="fin-card-title">
            <span className="reports-badge">SXFT5-222 • FINANCIAL</span>
            <h2 id="fin-card-title">Financial report</h2>
            <p>Gross sales, refunds, net revenue, payment method mix, and daily revenue trends.</p>
            <button
              type="button"
              className="reports-primary"
              onClick={() => navigate('/reports/financial')}
            >
              Open financial report →
            </button>
          </section>

          <section className="reports-panel" aria-labelledby="inv-card-title">
            <span className="reports-badge">SXFT5-223 • INVENTORY</span>
            <h2 id="inv-card-title">Inventory report</h2>
            <p>Supplies received, deducted in tests, manually removed, plus low-stock and expiration alerts.</p>
            <button
              type="button"
              className="reports-primary"
              onClick={() => navigate('/reports/inventory')}
            >
              Open inventory report →
            </button>
          </section>

          <section className="reports-panel" aria-labelledby="op-card-title">
            <span className="reports-badge">SXFT5-224 • OPERATIONAL</span>
            <h2 id="op-card-title">Operational report</h2>
            <p>Specimen-to-result turnaround times, completion rates, and analyzer maintenance metrics.</p>
            <button
              type="button"
              className="reports-primary"
              onClick={() => navigate('/reports/operational')}
            >
              Open operational report →
            </button>
          </section>

          <section className="reports-panel" aria-labelledby="compliance-title">
            <span className="reports-badge">SXFT5-225 • CSV EXPORT</span>
            <h2 id="compliance-title">Compliance report</h2>
            <p>Patient, specimen, and result details for completed and validated tests. Filtered by report date.</p>
            <p className="reports-note">CDC-style project format. Agency submission requirements may differ.</p>
            <div className="reports-header-actions">
              <button
                type="button"
                className="reports-primary"
                onClick={download}
                disabled={downloading || dirty || invalid}
                aria-busy={downloading}
              >
                {downloading ? 'Preparing CSV…' : 'Download compliance CSV'}
              </button>
              <button type="button" onClick={() => navigate('/reports/compliance')}>
                Preview &amp; export →
              </button>
            </div>
            {downloadStatus.error && <p role="alert" className="reports-error">{downloadStatus.error}</p>}
            <p role="status">{downloadStatus.message}</p>
          </section>

          <section className="reports-panel reports-panel-wide" aria-labelledby="audit-summary-title" aria-busy={loading}>
            <span className="reports-badge">SXFT5-226 • ACTIVITY OVERVIEW</span>
            <h2 id="audit-summary-title">Audit trail</h2>
            <p>Recorded actions during the applied period, filtered by activity timestamp.</p>
            <div aria-live="polite">
              {loading ? (
                <p>Loading audit summary…</p>
              ) : summary.error ? (
                <>
                  <p role="alert" className="reports-error">{summary.error}</p>
                  <button type="button" onClick={() => setRefresh((value) => value + 1)}>Retry</button>
                </>
              ) : (
                <>
                  <p className="reports-count">{summary.total.toLocaleString()}</p>
                  <p>{summary.total === 0 ? 'No audit entries in this period.' : 'Audit entries in this period'}</p>
                </>
              )}
            </div>
            <div className="reports-header-actions">
              <button
                type="button"
                className="reports-primary"
                onClick={() => navigate('/reports/audit-trail')}
              >
                Open audit trail view →
              </button>
              <Link className="reports-link" to="/activity-logs">
                Legacy activity logs →
              </Link>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
