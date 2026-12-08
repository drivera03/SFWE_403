import { useEffect, useMemo, useState } from 'react';
import {
  cancelSupplyOrder,
  createSupplyOrder,
  getLowStock,
  getSupplyOrders,
  receiveSupplyOrder,
} from '../services/inventory';

// ConOps 6.4.3: only the lab manager orders new reagents, test kits or
// consumables. Any lab staff member books a delivery into stock (6.4.4).
const EMPTY_ORDER = { item_name: '', quantity: '', supplier: '', expected_date: '', notes: '' };
const errorText = (err, fallback) => {
  const detail = err.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join(' ');
  return fallback;
};
const fmt = (value) => (value ? new Date(value).toLocaleString() : '—');
const STATUS_STYLE = {
  ordered: { background: '#e0f2fe', color: '#0369a1' },
  received: { background: '#dcfce7', color: '#15803d' },
  cancelled: { background: '#f1f5f9', color: '#64748b' },
};

export default function SupplyOrders({ isManager, itemNames = [], onStockChanged }) {
  const [orders, setOrders] = useState([]);
  const [lowStock, setLowStock] = useState([]);
  const [form, setForm] = useState(EMPTY_ORDER);
  const [receiving, setReceiving] = useState(null); // { id, quantity, lot_number, expiration_date }
  const [message, setMessage] = useState({ error: '', success: '' });
  const [busy, setBusy] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    Promise.all([getSupplyOrders(), isManager ? getLowStock().catch(() => []) : Promise.resolve([])])
      .then(([orderList, low]) => {
        if (ignore) return;
        setOrders(orderList);
        setLowStock(low);
      })
      .catch((err) => !ignore && setMessage({ error: errorText(err, 'Could not load supply orders.'), success: '' }));
    return () => {
      ignore = true;
    };
  }, [isManager, reloadKey]);

  // Low-stock items without an open order, suggested for reordering.
  const suggestions = useMemo(() => {
    const open = new Set(orders.filter((o) => o.status === 'ordered').map((o) => o.item_name));
    const seen = new Set();
    return lowStock.filter((i) => !open.has(i.item_name) && !seen.has(i.item_name) && seen.add(i.item_name));
  }, [orders, lowStock]);

  const run = async (action, success) => {
    setBusy(true);
    setMessage({ error: '', success: '' });
    try {
      await action();
      setMessage({ error: '', success });
      setReloadKey((k) => k + 1);
      return true;
    } catch (err) {
      setMessage({ error: errorText(err, 'The request failed.'), success: '' });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const placeOrder = async (e) => {
    e.preventDefault();
    const body = {
      item_name: form.item_name.trim(),
      quantity: Number(form.quantity),
      supplier: form.supplier.trim() || null,
      expected_date: form.expected_date || null,
      notes: form.notes.trim() || null,
    };
    if (await run(() => createSupplyOrder(body), `Ordered ${body.quantity} × ${body.item_name}.`)) setForm(EMPTY_ORDER);
  };

  const reorder = (item) =>
    setForm({ ...EMPTY_ORDER, item_name: item.item_name, quantity: String(Math.max(item.reorder_threshold, 1)) });

  const receive = async (e) => {
    e.preventDefault();
    const body = {
      quantity: receiving.quantity ? Number(receiving.quantity) : null,
      lot_number: receiving.lot_number.trim() || null,
      expiration_date: receiving.expiration_date || null,
    };
    if (await run(() => receiveSupplyOrder(receiving.id, body), 'Delivery added to inventory.')) {
      setReceiving(null);
      onStockChanged?.();
    }
  };

  return (
    <div id="supply-orders">
      {message.error && <div role="alert" className="state-error" style={{ borderRadius: 6, margin: '0 0 14px' }}>{message.error}</div>}
      {message.success && (
        <div role="status" style={{ background: '#f0fdf4', color: '#15803d', border: '1px solid #bbf7d0', padding: '10px 14px', borderRadius: 6, marginBottom: 14 }}>
          {message.success}
        </div>
      )}

      {isManager ? (
        <div className="intake-section-box" style={{ marginBottom: 20 }}>
          <h2 className="intake-section-title">Order supplies</h2>
          <p className="intake-section-desc">Only lab managers can order new reagents, test kits or consumables.</p>
          {suggestions.length > 0 && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, margin: '10px 0' }} aria-label="Low stock suggestions">
              <span style={{ fontSize: '0.85rem', color: '#64748b', alignSelf: 'center' }}>Low stock:</span>
              {suggestions.map((item) => (
                <button key={item.id} type="button" className="preset-chip" onClick={() => reorder(item)}>
                  Reorder {item.item_name} ({item.quantity} left)
                </button>
              ))}
            </div>
          )}
          <form onSubmit={placeOrder} id="supply-order-form">
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="order-item">Item *</label>
                <input id="order-item" list="order-item-names" required maxLength={200} value={form.item_name}
                  onChange={(e) => setForm({ ...form, item_name: e.target.value })} />
                <datalist id="order-item-names">
                  {itemNames.map((name) => <option key={name} value={name} />)}
                </datalist>
              </div>
              <div className="form-group">
                <label htmlFor="order-quantity">Quantity *</label>
                <input id="order-quantity" type="number" min="1" required value={form.quantity}
                  onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
              </div>
            </div>
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="order-supplier">Supplier</label>
                <input id="order-supplier" maxLength={200} value={form.supplier}
                  onChange={(e) => setForm({ ...form, supplier: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="order-expected">Expected delivery</label>
                <input id="order-expected" type="date" value={form.expected_date}
                  onChange={(e) => setForm({ ...form, expected_date: e.target.value })} />
              </div>
            </div>
            <div className="form-group">
              <label htmlFor="order-notes">Notes</label>
              <input id="order-notes" maxLength={2000} value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            </div>
            <button type="submit" className="btn btn-primary" disabled={busy} id="place-order-btn">Place order</button>
          </form>
        </div>
      ) : (
        <p className="intake-section-desc" style={{ marginBottom: 14 }}>
          Supplies are ordered by the lab manager. You can book an ordered delivery into stock when it arrives.
        </p>
      )}

      <div className="patient-table-card">
        <table className="patient-table" id="supply-orders-table">
          <thead>
            <tr>
              <th>Item</th><th>Qty</th><th>Supplier</th><th>Status</th><th>Ordered</th><th>Received</th><th />
            </tr>
          </thead>
          <tbody>
            {orders.length === 0 ? (
              <tr><td colSpan={7} style={{ textAlign: 'center', color: '#64748b' }}>No supply orders yet.</td></tr>
            ) : orders.map((o) => (
              <tr key={o.id}>
                <td>{o.item_name}{o.notes && <div style={{ fontSize: '0.75rem', color: '#64748b' }}>{o.notes}</div>}</td>
                <td>{o.received_quantity != null && o.received_quantity !== o.quantity
                  ? `${o.received_quantity} of ${o.quantity}` : o.quantity}</td>
                <td>{o.supplier || '—'}</td>
                <td>
                  <span style={{ ...STATUS_STYLE[o.status], padding: '2px 8px', borderRadius: 4, fontSize: '0.75rem', fontWeight: 600 }}>
                    {o.status}
                  </span>
                </td>
                <td>{fmt(o.ordered_at)}</td>
                <td>{fmt(o.received_at)}</td>
                <td style={{ whiteSpace: 'nowrap', textAlign: 'right' }}>
                  {o.status === 'ordered' && (
                    <>
                      <button type="button" className="btn btn-secondary btn-sm" disabled={busy}
                        onClick={() => setReceiving({ id: o.id, quantity: String(o.quantity), lot_number: '', expiration_date: '' })}>
                        Receive
                      </button>
                      {isManager && (
                        <button type="button" className="btn btn-secondary btn-sm" disabled={busy} style={{ marginLeft: 6 }}
                          onClick={() => run(() => cancelSupplyOrder(o.id), 'Order cancelled.')}>
                          Cancel
                        </button>
                      )}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {receiving && (
        <form onSubmit={receive} className="intake-section-box" style={{ marginTop: 16 }} id="receive-order-form">
          <h3 className="intake-section-title">Receive order #{receiving.id}</h3>
          <div className="form-row">
            <div className="form-group">
              <label htmlFor="recv-quantity">Quantity received</label>
              <input id="recv-quantity" type="number" min="1" required value={receiving.quantity}
                onChange={(e) => setReceiving({ ...receiving, quantity: e.target.value })} />
            </div>
            <div className="form-group">
              <label htmlFor="recv-lot">Lot number</label>
              <input id="recv-lot" maxLength={100} value={receiving.lot_number}
                onChange={(e) => setReceiving({ ...receiving, lot_number: e.target.value })} />
            </div>
            <div className="form-group">
              <label htmlFor="recv-expiry">Expiration date</label>
              <input id="recv-expiry" type="date" value={receiving.expiration_date}
                onChange={(e) => setReceiving({ ...receiving, expiration_date: e.target.value })} />
            </div>
          </div>
          <button type="submit" className="btn btn-primary" disabled={busy} id="confirm-receive-btn">Add to inventory</button>
          <button type="button" className="btn btn-secondary" style={{ marginLeft: 8 }} onClick={() => setReceiving(null)}>
            Cancel
          </button>
        </form>
      )}
    </div>
  );
}
