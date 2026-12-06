import { useEffect, useState } from 'react';
import { downloadCsvFile, getFinancialReport } from '../../services/reports';
import { apiErrorMessage } from '../../services/tests';
import { formatMoney } from '../../utils/pricing';

const formatMethod = (method) =>
  (method || 'unknown')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());

export default function FinancialReportView({ range, refreshTick = 0 }) {
  const [reload, setReload] = useState(0);
  const requestKey = JSON.stringify([range, refreshTick, reload]);
  const [state, setState] = useState({ key: '', data: null, error: '' });

  const loading = state.key !== requestKey;
  const { data, error } = state;

  useEffect(() => {
    const controller = new AbortController();
    getFinancialReport(range, controller.signal)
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
          error: apiErrorMessage(err, 'Unable to load financial report.'),
        });
      });
    return () => controller.abort();
  }, [range, requestKey]);

  const handleExportCsv = () => {
    if (!data) return;
    const headers = ['Section', 'Label', 'Count', 'Amount'];
    const rows = [
      ['Summary', 'Gross Sales', data.transaction_count, data.gross_sales],
      ['Summary', 'Refunds', data.refunded_count, data.refunds],
      ['Summary', 'Net Revenue', data.completed_count, data.net_revenue],
      ['Summary', 'Average Sale', data.completed_count, data.average_sale],
      ...data.by_payment_method.map((m) => ['Payment Method', formatMethod(m.payment_method), m.count, m.total]),
      ...data.daily.map((d) => ['Daily Revenue', d.date, d.count, d.total]),
    ];
    downloadCsvFile(`financial-report_${data.start}_${data.end}.csv`, headers, rows);
  };

  if (loading) {
    return (
      <section className="reports-panel" aria-busy="true">
        <p className="reports-loading-text">Loading financial report…</p>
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

  const maxDailyTotal = Math.max(1, ...(data.daily || []).map((d) => Number(d.total) || 0));

  return (
    <div className="reports-view-stack" id="financial-report-view">
      <div className="reports-section-header">
        <div>
          <span className="reports-badge">SXFT5-222 • FINANCIAL REPORT</span>
          <h2>Revenue &amp; Transaction Summary</h2>
          <p className="reports-note">
            Showing UTC dates <strong>{data.start}</strong> to <strong>{data.end}</strong>
          </p>
        </div>
        <div className="reports-header-actions">
          <button type="button" onClick={handleExportCsv}>
            Export CSV
          </button>
          <button type="button" className="reports-primary" onClick={() => window.print()}>
            Print Report
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="reports-kpi-grid">
        <article className="reports-kpi-card reports-kpi-accent">
          <span className="reports-kpi-label">Net Revenue</span>
          <strong className="reports-kpi-value">{formatMoney(data.net_revenue)}</strong>
          <span className="reports-kpi-sub">{data.completed_count} completed sale{data.completed_count === 1 ? '' : 's'}</span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Gross Sales</span>
          <strong className="reports-kpi-value">{formatMoney(data.gross_sales)}</strong>
          <span className="reports-kpi-sub">{data.transaction_count} total transaction{data.transaction_count === 1 ? '' : 's'}</span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Refunds</span>
          <strong className="reports-kpi-value reports-text-danger">{formatMoney(data.refunds)}</strong>
          <span className="reports-kpi-sub">{data.refunded_count} refunded transaction{data.refunded_count === 1 ? '' : 's'}</span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Average Sale</span>
          <strong className="reports-kpi-value">{formatMoney(data.average_sale)}</strong>
          <span className="reports-kpi-sub">Per completed order</span>
        </article>
      </div>

      <div className="reports-grid">
        {/* Payment Method Breakdown */}
        <section className="reports-panel" aria-labelledby="fin-methods-title">
          <h3 id="fin-methods-title">Completed Sales by Payment Method</h3>
          {data.by_payment_method.length === 0 ? (
            <p className="reports-empty">No completed transactions in this date range.</p>
          ) : (
            <div className="reports-table-wrap">
              <table className="reports-table">
                <thead>
                  <tr>
                    <th>Method</th>
                    <th>Count</th>
                    <th>Share</th>
                    <th className="num">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {data.by_payment_method.map((row) => {
                    const pct = data.net_revenue > 0 ? Math.round((row.total / data.net_revenue) * 100) : 0;
                    return (
                      <tr key={row.payment_method}>
                        <td><strong>{formatMethod(row.payment_method)}</strong></td>
                        <td>{row.count}</td>
                        <td>
                          <div className="reports-bar-cell">
                            <div className="reports-bar-track">
                              <div className="reports-bar-fill" style={{ width: `${Math.min(100, pct)}%` }} />
                            </div>
                            <span>{pct}%</span>
                          </div>
                        </td>
                        <td className="num"><strong>{formatMoney(row.total)}</strong></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Daily Breakdown */}
        <section className="reports-panel" aria-labelledby="fin-daily-title">
          <h3 id="fin-daily-title">Daily Revenue Breakdown</h3>
          {data.daily.length === 0 ? (
            <p className="reports-empty">No completed daily revenue recorded in this period.</p>
          ) : (
            <div className="reports-table-wrap">
              <table className="reports-table">
                <thead>
                  <tr>
                    <th>Date (UTC)</th>
                    <th>Sales</th>
                    <th>Volume</th>
                    <th className="num">Net Total</th>
                  </tr>
                </thead>
                <tbody>
                  {data.daily.map((day) => {
                    const widthPct = Math.round(((Number(day.total) || 0) / maxDailyTotal) * 100);
                    return (
                      <tr key={day.date}>
                        <td><code>{day.date}</code></td>
                        <td>{day.count}</td>
                        <td>
                          <div className="reports-bar-track">
                            <div className="reports-bar-fill reports-bar-emerald" style={{ width: `${widthPct}%` }} />
                          </div>
                        </td>
                        <td className="num"><strong>{formatMoney(day.total)}</strong></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
