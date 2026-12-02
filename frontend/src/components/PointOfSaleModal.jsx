import { useState } from 'react';
import { Link } from 'react-router-dom';
import CheckoutForm from './CheckoutForm';
import { priceForTest } from '../utils/pricing';

const INITIAL_ITEMS = [
  { description: 'Complete Blood Count (CBC)', amount: priceForTest('CBC').toFixed(2) },
];

export default function PointOfSaleModal({ isOpen, onClose, patient = null, onPurchaseComplete }) {
  const [items, setItems] = useState(INITIAL_ITEMS);
  const [receipt, setReceipt] = useState(null);

  if (!isOpen) return null;

  const handleComplete = (res) => {
    setReceipt(res);
    if (onPurchaseComplete) onPurchaseComplete(res);
  };

  const handlePrint = () => {
    window.print();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(15, 23, 42, 0.65)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 9999,
        padding: '16px',
      }}
    >
      <div
        style={{
          background: '#ffffff',
          borderRadius: '12px',
          maxWidth: '540px',
          width: '100%',
          padding: '24px',
          boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.2)',
          maxHeight: '90vh',
          overflowY: 'auto',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ fontSize: '1.4rem' }}>🧾</span>
            <h3 style={{ margin: 0, fontSize: '1.2rem', color: '#0f172a', fontWeight: 700 }}>
              Point of Sale Checkout &amp; Receipt
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{
              background: 'none',
              border: 'none',
              fontSize: '1.25rem',
              color: '#64748b',
              cursor: 'pointer',
            }}
          >
            ✕
          </button>
        </div>

        {receipt ? (
          <div>
            <div style={{ background: '#f0fdf4', border: '1px solid #bbf7d0', padding: '12px', borderRadius: '6px', color: '#166534', fontSize: '0.85rem', marginBottom: '16px' }}>
              ✓ Purchase completed successfully. Receipt generated.
            </div>

            <pre
              className="printable-receipt"
              style={{
                background: '#f8fafc',
                border: '1px solid #cbd5e1',
                borderRadius: '8px',
                padding: '16px',
                fontFamily: 'monospace',
                fontSize: '0.8rem',
                color: '#0f172a',
                overflowX: 'auto',
                whiteSpace: 'pre-wrap',
                marginBottom: '16px',
              }}
            >
              {receipt.formatted_receipt}
            </pre>

            <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: '10px' }}>
              <Link
                to={`/purchases/${receipt.id}/receipt`}
                style={{ marginRight: 'auto', color: '#0284c7', fontSize: '0.85rem', fontWeight: 600 }}
              >
                Open receipt page
              </Link>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setReceipt(null);
                  setItems(INITIAL_ITEMS);
                  onClose();
                }}
                style={{ padding: '8px 16px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff', color: '#334155', cursor: 'pointer', fontWeight: 600 }}
              >
                Close
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handlePrint}
                style={{ padding: '8px 18px', background: '#059669', color: '#fff', border: 'none', borderRadius: '6px', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '6px' }}
              >
                <span>🖨️ Print Receipt</span>
              </button>
            </div>
          </div>
        ) : (
          <CheckoutForm
            patient={patient}
            items={items}
            setItems={setItems}
            onComplete={handleComplete}
            onCancel={onClose}
          />
        )}
      </div>
    </div>
  );
}