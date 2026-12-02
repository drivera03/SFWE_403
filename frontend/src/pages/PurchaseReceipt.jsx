import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getPurchaseReceipt, apiErrorMessage } from '../services/tests';
import { paymentLabel } from '../utils/payment';
import '../styles/patients.css';

// SXFT5-214: view and print a purchase receipt from GET /purchases/{id}/receipt
export default function PurchaseReceipt() {
  const { id } = useParams();
  const [receipt, setReceipt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let ignore = false;
    getPurchaseReceipt(id)
      .then((data) => {
        if (!ignore) setReceipt(data);
      })
      .catch((err) => {
        if (ignore) return;
        if (err?.response?.status === 404) {
          setError('Receipt not found.');
        } else if (err?.response?.status === 403) {
          setError('You do not have permission to view receipts.');
        } else {
          setError(apiErrorMessage(err, 'Could not load the receipt.'));
        }
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [id]);

  // Back returns to the register, keeping the same patient selected.
  const backLink = receipt?.patient_id ? `/checkout?patient=${receipt.patient_id}` : '/checkout';

  return (
    <div style={{ width: '100%', maxWidth: '640px', margin: '24px auto', padding: '0 16px', boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
        <h2 style={{ margin: 0, color: '#0f172a' }}>Receipt</h2>
        <div style={{ display: 'flex', gap: '16px' }}>
          <Link to="/checkout" style={{ color: '#059669', fontWeight: 600, fontSize: '0.9rem' }}>
            + New sale
          </Link>
          <Link to={backLink} style={{ color: '#0284c7', fontWeight: 600, fontSize: '0.9rem' }}>
            ← Back
          </Link>
        </div>
      </div>

      {loading && <p>Loading receipt...</p>}

      {!loading && error && (
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '6px' }}>
          {error}
        </div>
      )}

      {!loading && receipt && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px 16px', fontSize: '0.9rem', color: '#334155', marginBottom: '16px' }}>
            <div><strong>Receipt #:</strong> {receipt.receipt_number}</div>
            <div><strong>Total:</strong> ${receipt.total.toFixed(2)}</div>
            <div><strong>Patient:</strong> {receipt.patient_name || 'Walk-In / Self-Pay'}</div>
            <div><strong>Payment:</strong> {paymentLabel(receipt.payment_method)}</div>
            <div><strong>Signed by:</strong> {receipt.signature_name || 'Not signed'}</div>
            <div><strong>Date:</strong> {new Date(receipt.created_at).toLocaleString()}</div>
          </div>

          <div className="printable-receipt">
            <pre
              style={{
                background: '#f8fafc',
                border: '1px solid #cbd5e1',
                borderRadius: '8px',
                padding: '16px',
                fontFamily: 'monospace',
                fontSize: '0.85rem',
                color: '#0f172a',
                overflowX: 'auto',
                whiteSpace: 'pre',
              }}
            >
              {receipt.formatted_receipt}
            </pre>

            {receipt.signature_image && (
              <div style={{ marginTop: '16px' }}>
                <div style={{ fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '6px' }}>Customer Signature</div>
                <img
                  src={receipt.signature_image}
                  alt="Customer signature"
                  style={{ display: 'block', maxWidth: '100%', maxHeight: '160px', border: '1px solid #cbd5e1', borderRadius: '6px', background: '#fff' }}
                />
                <div style={{ fontSize: '0.8rem', color: '#64748b', marginTop: '4px' }}>
                  Signed by {receipt.signature_name || 'customer'}
                  {receipt.signed_at ? ` on ${new Date(receipt.signed_at).toLocaleString()}` : ''}
                </div>
              </div>
            )}
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '16px' }}>
            <button
              type="button"
              onClick={() => window.print()}
              style={{ padding: '8px 18px', background: '#059669', color: '#fff', border: 'none', borderRadius: '6px', fontWeight: 600, cursor: 'pointer' }}
            >
              🖨️ Print Receipt
            </button>
          </div>
        </>
      )}
    </div>
  );
}