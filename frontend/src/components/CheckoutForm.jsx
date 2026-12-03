import { useRef, useState } from 'react';
import { createPurchase, apiErrorMessage } from '../services/tests';
import { formatMoney } from '../utils/pricing';
import { DEFAULT_PAYMENT_TYPE } from '../utils/payment';
import PaymentTypeSelector from './PaymentTypeSelector';
import SignaturePad from './SignaturePad';

const inputStyle = {
  padding: '6px 10px',
  fontSize: '0.85rem',
  borderRadius: '6px',
  border: '1px solid #cbd5e1',
  boxSizing: 'border-box',
};

const labelStyle = {
  display: 'block',
  fontSize: '0.85rem',
  fontWeight: 600,
  color: '#334155',
  marginBottom: '6px',
};

// Cart + payment + signature form shared by the /checkout page and PointOfSaleModal.
// `items` is controlled by the parent so it can add tests to the cart.
export default function CheckoutForm({ patient = null, items, setItems, onComplete, onCancel }) {
  const [paymentMethod, setPaymentMethod] = useState(DEFAULT_PAYMENT_TYPE);
  const [notes, setNotes] = useState('');
  // SXFT5-208: customer signature confirmation
  const [signatureName, setSignatureName] = useState('');
  // Drawn signature from the signature pad (PNG data URL), null until the customer signs
  const [signatureImage, setSignatureImage] = useState(null);
  const signaturePadRef = useRef(null);
  // The total the customer agreed to. If the cart changes, they must confirm again.
  const [confirmedTotal, setConfirmedTotal] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const totalAmount = items.reduce((acc, it) => acc + (parseFloat(it.amount) || 0), 0);
  const totalKey = totalAmount.toFixed(2);
  const signatureConfirmed = confirmedTotal === totalKey;
  const canSubmit = items.length > 0 && signatureConfirmed && signatureName.trim() !== '' && !!signatureImage;

  const handleAddItem = () => {
    setItems((prev) => [...prev, { description: '', amount: '' }]);
  };

  const handleRemoveItem = (index) => {
    setItems((prev) => prev.filter((_, i) => i !== index));
  };

  const handleItemChange = (index, field, value) => {
    setItems((prev) => prev.map((item, i) => (i === index ? { ...item, [field]: value } : item)));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (items.length === 0) {
      setError('At least one line item is required.');
      return;
    }
    if (!canSubmit) {
      setError('The customer must sign, type their name, and confirm before you charge.');
      return;
    }

    try {
      setLoading(true);
      setError('');
      const payload = {
        patient_id: patient?.id || null,
        payment_method: paymentMethod,
        items: items.map((it) => ({
          description: it.description?.trim() || 'Lab Service',
          amount: parseFloat(it.amount) || 0,
          ...(it.test_id ? { test_id: it.test_id } : {}),
        })),
        notes: notes.trim() || null,
        signature_confirmed: signatureConfirmed,
        signature_name: signatureName.trim(),
        signature_image: signatureImage,
      };

      const receipt = await createPurchase(payload);
      setSignatureName('');
      signaturePadRef.current?.clear();
      setConfirmedTotal(null);
      setNotes('');
      setPaymentMethod(DEFAULT_PAYMENT_TYPE);
      if (onComplete) onComplete(receipt);
    } catch (err) {
      if (err?.response?.status === 403) {
        setError('You do not have permission to complete purchases.');
      } else {
        setError(apiErrorMessage(err, 'Failed to complete point-of-sale transaction.'));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      {error && (
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '6px', fontSize: '0.85rem', marginBottom: '14px' }}>
          {error}
        </div>
      )}

      <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px', marginBottom: '16px' }}>
        <div style={{ fontSize: '0.8rem', color: '#64748b' }}>Patient Account:</div>
        <div style={{ fontSize: '0.95rem', fontWeight: 700, color: '#0f172a' }}>
          {patient ? `${patient.first_name} ${patient.last_name} (ID: #${patient.id})` : 'Walk-In / Self-Pay'}
        </div>
      </div>

      <div style={{ marginBottom: '14px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
          <label style={{ fontSize: '0.85rem', fontWeight: 600, color: '#334155' }}>Line Items</label>
          <button
            type="button"
            onClick={handleAddItem}
            style={{ background: 'none', border: 'none', color: '#0284c7', fontSize: '0.8rem', cursor: 'pointer', fontWeight: 600 }}
          >
            + Add Item
          </button>
        </div>

        {items.length === 0 && (
          <div style={{ fontSize: '0.85rem', color: '#64748b', padding: '10px 0' }}>
            Cart is empty. Add a patient test or a manual item.
          </div>
        )}

        {items.map((item, idx) => (
          <div key={idx} style={{ display: 'flex', gap: '8px', marginBottom: '8px', alignItems: 'center' }}>
            <input
              type="text"
              placeholder="Service description"
              value={item.description}
              onChange={(e) => handleItemChange(idx, 'description', e.target.value)}
              style={{ ...inputStyle, flex: 2, minWidth: 0 }}
              required
            />
            <input
              type="number"
              step="0.01"
              min="0"
              placeholder="0.00"
              value={item.amount}
              onChange={(e) => handleItemChange(idx, 'amount', e.target.value)}
              // Select the current value on focus so typing replaces it instead of appending to "0.00".
              onFocus={(e) => e.target.select()}
              style={{ ...inputStyle, width: '90px' }}
              required
            />
            <button
              type="button"
              onClick={() => handleRemoveItem(idx)}
              title="Remove item"
              style={{ background: 'none', border: 'none', color: '#ef4444', fontSize: '1rem', cursor: 'pointer', padding: '0 4px' }}
            >
              ✕
            </button>
          </div>
        ))}

        <div style={{ textAlign: 'right', marginTop: '10px', fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
          Total: {formatMoney(totalAmount)}
        </div>
      </div>

      <div style={{ marginBottom: '14px' }}>
        <PaymentTypeSelector value={paymentMethod} onChange={setPaymentMethod} disabled={loading} />
      </div>

      <div style={{ marginBottom: '18px' }}>
        <label style={labelStyle}>Transaction Notes:</label>
        <input
          type="text"
          placeholder="Optional notes or authorization code"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          style={{ ...inputStyle, width: '100%' }}
        />
      </div>

      <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '12px', marginBottom: '18px' }}>
        <label style={labelStyle}>Customer Signature:</label>
        <div style={{ marginBottom: '10px' }}>
          <SignaturePad ref={signaturePadRef} onChange={setSignatureImage} disabled={loading} />
        </div>
        <label htmlFor="pos-signature-name" style={labelStyle}>
          Printed Name:
        </label>
        <input
          id="pos-signature-name"
          type="text"
          placeholder="Full name"
          value={signatureName}
          onChange={(e) => setSignatureName(e.target.value)}
          maxLength={200}
          style={{ ...inputStyle, width: '100%', fontSize: '0.95rem', fontStyle: 'italic', marginBottom: '8px' }}
        />
        <label style={{ display: 'flex', alignItems: 'flex-start', gap: '8px', fontSize: '0.8rem', color: '#334155', cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={signatureConfirmed}
            onChange={(e) => setConfirmedTotal(e.target.checked ? totalKey : null)}
            style={{ marginTop: '2px' }}
          />
          <span>I confirm this charge of {formatMoney(totalAmount)} is correct and I agree to pay it.</span>
        </label>
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
        {onCancel && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onCancel}
            disabled={loading}
            style={{ padding: '8px 16px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff', color: '#334155', cursor: 'pointer', fontWeight: 600 }}
          >
            Cancel
          </button>
        )}
        <button
          type="submit"
          className="btn btn-primary"
          disabled={loading || !canSubmit}
          style={{
            padding: '8px 18px',
            borderRadius: '6px',
            border: 'none',
            background: '#059669',
            color: '#fff',
            cursor: loading || !canSubmit ? 'not-allowed' : 'pointer',
            opacity: loading || !canSubmit ? 0.6 : 1,
            fontWeight: 600,
          }}
        >
          {loading ? 'Processing...' : `Charge ${formatMoney(totalAmount)} & Print Receipt`}
        </button>
      </div>
    </form>
  );
}
