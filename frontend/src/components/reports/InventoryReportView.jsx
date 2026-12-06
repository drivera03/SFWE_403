import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { downloadCsvFile, getInventoryReport } from '../../services/reports';
import { apiErrorMessage } from '../../services/tests';

function AlertLotTable({ title, badgeClass, items, emptyText, columns }) {
  return (
    <section className="reports-panel">
      <div className="reports-subpanel-head">
        <h3>{title}</h3>
        <span className={`reports-pill ${badgeClass}`}>{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="reports-empty-ok">{emptyText}</p>
      ) : (
        <div className="reports-table-wrap">
          <table className="reports-table">
            <thead>
              <tr>
                <th>Item</th>
                <th>Lot #</th>
                <th className="num">Qty</th>
                <th>{columns.extraHeader}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((lot) => (
                <tr key={lot.id}>
                  <td><strong>{lot.item_name}</strong></td>
                  <td><code>{lot.lot_number || '—'}</code></td>
                  <td className="num">{lot.quantity}</td>
                  <td>{columns.renderExtra(lot)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function InventoryReportView({ range, refreshTick = 0 }) {
  const [reload, setReload] = useState(0);
  const [search, setSearch] = useState('');
  const requestKey = JSON.stringify([range, refreshTick, reload]);
  const [state, setState] = useState({ key: '', data: null, error: '' });

  const loading = state.key !== requestKey;
  const { data, error } = state;

  useEffect(() => {
    const controller = new AbortController();
    getInventoryReport(range, controller.signal)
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
          error: apiErrorMessage(err, 'Unable to load inventory report.'),
        });
      });
    return () => controller.abort();
  }, [range, requestKey]);

  const handleExportCsv = () => {
    if (!data) return;
    const headers = ['Item Name', 'Received', 'Used', 'Removed', 'Current On-Hand'];
    const rows = data.items.map((row) => [
      row.item_name,
      row.received,
      row.used,
      row.removed,
      row.on_hand,
    ]);
    downloadCsvFile(`inventory-report_${data.start}_${data.end}.csv`, headers, rows);
  };

  if (loading) {
    return (
      <section className="reports-panel" aria-busy="true">
        <p className="reports-loading-text">Loading inventory report…</p>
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

  const filteredItems = (data.items || []).filter((item) =>
    item.item_name.toLowerCase().includes(search.trim().toLowerCase())
  );

  const alertCount =
    (data.low_stock?.length || 0) +
    (data.expiring_soon?.length || 0) +
    (data.expired?.length || 0);

  return (
    <div className="reports-view-stack" id="inventory-report-view">
      <div className="reports-section-header">
        <div>
          <span className="reports-badge">SXFT5-223 • INVENTORY REPORT</span>
          <h2>Supply Usage &amp; Current Stock Status</h2>
          <p className="reports-note">
            Supply movements for <strong>{data.start}</strong> to <strong>{data.end}</strong> (UTC). Alert panels reflect live current stock.
          </p>
        </div>
        <div className="reports-header-actions">
          <Link to="/inventory" className="reports-btn-link">
            Manage Inventory →
          </Link>
          <button type="button" onClick={handleExportCsv}>
            Export CSV
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="reports-kpi-grid">
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Supplies Received</span>
          <strong className="reports-kpi-value reports-text-success">+{data.totals.received}</strong>
          <span className="reports-kpi-sub">Units logged in period</span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Used in Testing</span>
          <strong className="reports-kpi-value">{data.totals.used}</strong>
          <span className="reports-kpi-sub">Auto-deducted at intake</span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Manually Removed</span>
          <strong className="reports-kpi-value reports-text-warn">{data.totals.removed}</strong>
          <span className="reports-kpi-sub">Expired / damaged / audit</span>
        </article>
        <article className="reports-kpi-card">
          <span className="reports-kpi-label">Live Stock Alerts</span>
          <strong className={`reports-kpi-value ${alertCount > 0 ? 'reports-text-danger' : 'reports-text-success'}`}>
            {alertCount}
          </strong>
          <span className="reports-kpi-sub">
            {data.low_stock.length} low • {data.expiring_soon.length} expiring • {data.expired.length} expired
          </span>
        </article>
      </div>

      {/* Movement Table */}
      <section className="reports-panel" aria-labelledby="inv-movement-title">
        <div className="reports-subpanel-head">
          <h3 id="inv-movement-title">Supply Movement &amp; On-Hand Quantities</h3>
          <input
            type="search"
            className="reports-search-input"
            placeholder="Filter by supply name..."
            aria-label="Filter supplies"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {filteredItems.length === 0 ? (
          <p className="reports-empty">No inventory items match the selected filter.</p>
        ) : (
          <div className="reports-table-wrap">
            <table className="reports-table">
              <thead>
                <tr>
                  <th>Supply Item</th>
                  <th className="num">Received</th>
                  <th className="num">Used</th>
                  <th className="num">Removed</th>
                  <th className="num">Current On-Hand</th>
                </tr>
              </thead>
              <tbody>
                {filteredItems.map((row) => (
                  <tr key={row.item_name}>
                    <td><strong>{row.item_name}</strong></td>
                    <td className="num">{row.received > 0 ? `+${row.received}` : '0'}</td>
                    <td className="num">{row.used}</td>
                    <td className="num">{row.removed}</td>
                    <td className="num">
                      <span className={`reports-pill ${row.on_hand <= 0 ? 'reports-pill-danger' : 'reports-pill-neutral'}`}>
                        {row.on_hand}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Alert Lot Panels */}
      <div className="reports-alerts-grid">
        <AlertLotTable
          title="Low Stock Lots"
          badgeClass={data.low_stock.length > 0 ? 'reports-pill-warn' : 'reports-pill-ok'}
          items={data.low_stock}
          emptyText="All items are above reorder threshold."
          columns={{
            extraHeader: 'Threshold',
            renderExtra: (lot) => lot.reorder_threshold,
          }}
        />
        <AlertLotTable
          title="Expiring Within 30 Days"
          badgeClass={data.expiring_soon.length > 0 ? 'reports-pill-warn' : 'reports-pill-ok'}
          items={data.expiring_soon}
          emptyText="No active lots expiring within 30 days."
          columns={{
            extraHeader: 'Expires',
            renderExtra: (lot) => <code>{lot.expiration_date}</code>,
          }}
        />
        <AlertLotTable
          title="Expired Lots Still in Stock"
          badgeClass={data.expired.length > 0 ? 'reports-pill-danger' : 'reports-pill-ok'}
          items={data.expired}
          emptyText="No expired lots remaining in stock."
          columns={{
            extraHeader: 'Expired On',
            renderExtra: (lot) => <code className="reports-text-danger">{lot.expiration_date}</code>,
          }}
        />
      </div>
    </div>
  );
}
