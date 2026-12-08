import { useState } from 'react';
import { recordInventoryUse } from '../services/inventory';

// ConOps 6.4.5: the lab manager updates inventory when supplies are used
// outside test intake (calibration, QC, spillage...). Logged with the reason.
const REASONS = ['Calibration', 'Quality control run', 'Maintenance', 'Spillage / damage', 'Training'];

export default function RecordUsageModal({ item, onClose, onRecorded }) {
  const [quantity, setQuantity] = useState('1');
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      const updated = await recordInventoryUse(item.id, Number(quantity), reason.trim());
      onRecorded?.(updated);
      onClose();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not record the usage.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="usage-modal-title">
      <div className="modal-card">
        <div className="modal-header">
          <h2 id="usage-modal-title">Record usage</h2>
          <button type="button" className="modal-close-btn" onClick={onClose} aria-label="Close dialog">×</button>
        </div>
        <form onSubmit={submit} id="record-usage-form">
          <div className="modal-body">
            <p style={{ margin: 0, color: '#475569', fontSize: '0.9rem' }}>
              <strong>{item.item_name}</strong>
              {item.lot_number && <> · Lot {item.lot_number}</>} · {item.quantity} in stock
            </p>
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="usage-quantity">Quantity used</label>
                <input id="usage-quantity" type="number" min="1" max={item.quantity} required
                  value={quantity} onChange={(e) => setQuantity(e.target.value)} />
              </div>
              <div className="form-group">
                <label htmlFor="usage-reason">Reason</label>
                <input id="usage-reason" list="usage-reasons" required maxLength={500}
                  placeholder="e.g. Calibration" value={reason} onChange={(e) => setReason(e.target.value)} />
                <datalist id="usage-reasons">
                  {REASONS.map((r) => <option key={r} value={r} />)}
                </datalist>
              </div>
            </div>
            {error && (
              <div role="alert" style={{ color: '#b91c1c', background: '#fef2f2', padding: '8px 12px', borderRadius: 6, fontSize: '0.85rem' }}>
                {error}
              </div>
            )}
            <div className="modal-actions">
              <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>Cancel</button>
              <button type="submit" className="btn-register" disabled={saving} id="confirm-usage-btn">
                {saving ? 'Saving...' : 'Record usage'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
