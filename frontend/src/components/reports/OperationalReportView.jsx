import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { downloadCsvFile, getOperationalReport } from '../../services/reports';
import { apiErrorMessage } from '../../services/tests';

const fmtHours = (val) => (val === null || val === undefined ? '—' : `${val}h`);

export default function OperationalReportView({ range, refreshTick = 0 }) {
  const [reload, setReload] = useState(0);
  const requestKey = JSON.stringify([range, refreshTick, reload]);
  const [state, setState] = useState({ key: '', data: null, error: '' });

  const loading = state.key !== requestKey;
  const { data, error } = state;

  useEffect(() => {
    const controller = new AbortController();
    getOperationalReport(range, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setState({ key: requestKey, data: res, error: '' });
        }
      })
      .catch((err) => {
        if (controller.signal.aborted || err.code === 'ERR_CANCELED') return;
        setState({
          key: requestKey,
          data: null,
          error: apiErrorMessage(err, 'Unable to load operational report.'),
        });
      });
    return () => controller.abort();
  }, [range, requestKey]);

  const handleExportCsv = () => {
    if (!data) return;
    const headers = [
      'Instrument',
      'Tests Run',
      'Completed',
      'Pending',
      'Completion Rate',
      'Avg Turnaround (h)',
      'Maintenance Count',
      'Next Due',
      'Overdue',
    ];
    const rows = data.machines.map((m) => [
      m.name,
      m.tests_run,
      m.tests_completed,
      m.tests_pending,
      m.completion_rate === null ? 'N/A' : `${Math.round(m.completion_rate * 100)}%`,
      m.turnaround?.average_hours ?? 'N/A',
      m.maintenance_count,
      m.next_maintenance_due ?? 'Not scheduled',
      m.maintenance_overdue ? 'Yes' : 'No',
    ]);
    downloadCsvFile(
      `operational-report_${data.start || 'all'}_${data.end || 'all'}.csv`,
      headers,
      rows
    );
  };

  if (loading) {
    return (
      <section className="reports-panel" aria-busy="true">
        <p className="reports-loading-text">Loading operational report…</p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="reports-panel">
        <p role="alert" className="reports-error">{error}</p>
        <button type="button" onClick={() => setReload((n) => n + 1)}>Retry</button>
      </section>
    );
  }

  if (!data) return null;

  const overdueCount = (data.machines || []).filter((m) => m.maintenance_overdue).length;
  const statusEntries = Object.entries(data.status_counts || {});

  return (
    <div className="reports-view-stack" id="operational-report-view">
      <div className="reports-section-header">
        <div>
          <span className="reports-badge">SXFT5-224 • OPERATIONAL REPORT</span>
          <h2>Turnaround Time &amp; Analyzer Performance</h2>
          <p className="reports-note">
            {data.start && data.end
              ? <>Collection window: <strong>{data.start}</strong> to <strong>{data.end}</strong> (UTC)</>
              : 'Covering all recorded tests across all dates'}
          </p>
        </div>
        <div className="reports-header-actions">
          <Link to="/equipment/maintenance" className="reports-btn-link">
            Equipment Maintenance →
          </Link>
          <button type="button" onClick={handleExportCsv}>
            Export CSV
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="reports-kpi-grid">
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Total Tests Collected</span>
          <strong className="reports-kpi-value">{data.test_count}</strong>
          <div className="reports-status-pills">
            {statusEntries.length === 0 ? (
              <span className="reports-kpi-sub">No tests in range</span>
            ) : (
              statusEntries.map(([st, count]) => (
                <span key={st} className="reports-pill reports-pill-neutral">
                  {st}: {count}
                </span>
              ))
            )}
          </div>
        </article>
        <article className="reports-kpi-card reports-kpi-accent">
          <span className="reports-kpi-label">Avg Turnaround</span>
          <strong className="reports-kpi-value">{fmtHours(data.turnaround?.average_hours)}</strong>
          <span className="reports-kpi-sub">
            From {data.turnaround?.count ?? 0} resulted test{data.turnaround?.count === 1 ? '' : 's'}
          </span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Median Turnaround</span>
          <strong className="reports-kpi-value">{fmtHours(data.turnaround?.median_hours)}</strong>
          <span className="reports-kpi-sub">
            Range: {fmtHours(data.turnaround?.min_hours)} – {fmtHours(data.turnaround?.max_hours)}
          </span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Active Instruments</span>
          <strong className="reports-kpi-value">{data.machines.length}</strong>
          <span className={`reports-kpi-sub ${overdueCount > 0 ? 'reports-text-danger' : ''}`}>
            {overdueCount > 0
              ? `${overdueCount} overdue maintenance`
              : 'All maintenance schedules current'}
          </span>
        </article>
      </div>

      {/* Turnaround by Test */}
      <section className="reports-panel" aria-labelledby="op-tat-title">
        <h3 id="op-tat-title">Turnaround Time by Test Type</h3>
        {data.turnaround_by_test.length === 0 ? (
          <p className="reports-empty">No completed test turnaround timestamps recorded in this range.</p>
        ) : (
          <div className="reports-table-wrap">
            <table className="reports-table">
              <thead>
                <tr>
                  <th>Test Name</th>
                  <th className="num">Resulted Count</th>
                  <th className="num">Average</th>
                  <th className="num">Median</th>
                  <th className="num">Min</th>
                  <th className="num">Max</th>
                </tr>
              </thead>
              <tbody>
                {data.turnaround_by_test.map((row) => (
                  <tr key={row.test_name}>
                    <td><strong>{row.test_name}</strong></td>
                    <td className="num">{row.count}</td>
                    <td className="num"><strong>{fmtHours(row.average_hours)}</strong></td>
                    <td className="num">{fmtHours(row.median_hours)}</td>
                    <td className="num">{fmtHours(row.min_hours)}</td>
                    <td className="num">{fmtHours(row.max_hours)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Machine / Analyzer Performance */}
      <section className="reports-panel" aria-labelledby="op-machines-title">
        <h3 id="op-machines-title">Instrument &amp; Analyzer Performance</h3>
        {data.machines.length === 0 ? (
          <p className="reports-empty">No instruments configured.</p>
        ) : (
          <div className="reports-table-wrap">
            <table className="reports-table">
              <thead>
                <tr>
                  <th>Instrument</th>
                  <th className="num">Tests Run</th>
                  <th className="num">Completed</th>
                  <th className="num">Pending</th>
                  <th>Completion Rate</th>
                  <th className="num">Avg TAT</th>
                  <th className="num">Maint. Logs</th>
                  <th>Maintenance Status</th>
                </tr>
              </thead>
              <tbody>
                {data.machines.map((m) => {
                  const pct = m.completion_rate === null ? null : Math.round(m.completion_rate * 100);
                  return (
                    <tr key={m.instrument_id}>
                      <td><strong>{m.name}</strong></td>
                      <td className="num">{m.tests_run}</td>
                      <td className="num">{m.tests_completed}</td>
                      <td className="num">{m.tests_pending}</td>
                      <td>
                        {pct === null ? (
                          <span className="reports-note">—</span>
                        ) : (
                          <div className="reports-bar-cell">
                            <div className="reports-bar-track">
                              <div className="reports-bar-fill" style={{ width: `${pct}%` }} />
                            </div>
                            <span>{pct}%</span>
                          </div>
                        )}
                      </td>
                      <td className="num">{fmtHours(m.turnaround?.average_hours)}</td>
                      <td className="num">{m.maintenance_count}</td>
                      <td>
                        {m.maintenance_overdue ? (
                          <span className="reports-pill reports-pill-danger">
                            Overdue ({m.next_maintenance_due})
                          </span>
                        ) : m.next_maintenance_due ? (
                          <span className="reports-pill reports-pill-ok">
                            Due {m.next_maintenance_due}
                          </span>
                        ) : (
                          <span className="reports-pill reports-pill-neutral">No schedule</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
