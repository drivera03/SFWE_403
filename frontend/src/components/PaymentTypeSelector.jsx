import { useState } from 'react';
import { PAYMENT_TYPES } from '../utils/payment';
import { CashIcon, CheckIcon, CreditCardIcon } from './Icons';

const ICONS = {
  credit_card: CreditCardIcon,
  debit_card: CreditCardIcon,
  cash: CashIcon,
};

// Visually hidden but still focusable, so native radio keyboard behavior works.
const hiddenRadio = {
  position: 'absolute',
  opacity: 0,
  width: 1,
  height: 1,
  margin: 0,
  pointerEvents: 'none',
};

// SXFT5-207: card-style payment type picker used by CheckoutForm.
export default function PaymentTypeSelector({ value, onChange, disabled = false, name = 'payment_method' }) {
  const [focused, setFocused] = useState(null);

  return (
    <fieldset style={{ border: 'none', padding: 0, margin: 0 }} disabled={disabled}>
      <legend style={{ fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '6px', padding: 0 }}>
        Payment Method:
      </legend>
      <div style={{ display: 'grid', gridTemplateColumns: `repeat(${PAYMENT_TYPES.length}, 1fr)`, gap: '8px' }}>
        {PAYMENT_TYPES.map((type) => {
          const selected = value === type.value;
          const Icon = ICONS[type.value] || CreditCardIcon;
          return (
            <label
              key={type.value}
              style={{
                position: 'relative',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: '4px',
                padding: '10px 6px',
                borderRadius: '8px',
                border: `${selected ? 2 : 1}px solid ${selected ? '#059669' : '#cbd5e1'}`,
                background: selected ? '#ecfdf5' : '#ffffff',
                color: selected ? '#047857' : '#334155',
                fontSize: '0.85rem',
                fontWeight: 600,
                cursor: disabled ? 'not-allowed' : 'pointer',
                opacity: disabled ? 0.6 : 1,
                boxShadow: focused === type.value ? '0 0 0 3px rgba(2, 132, 199, 0.35)' : 'none',
                userSelect: 'none',
              }}
            >
              <input
                type="radio"
                name={name}
                value={type.value}
                checked={selected}
                onChange={() => onChange(type.value)}
                onFocus={() => setFocused(type.value)}
                onBlur={() => setFocused(null)}
                style={hiddenRadio}
              />
              {selected && (
                <span style={{ position: 'absolute', top: '4px', right: '6px', color: '#059669' }}>
                  <CheckIcon size={14} />
                </span>
              )}
              <Icon size={22} />
              <span>{type.label}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
