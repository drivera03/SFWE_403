// SXFT5-207: payment types accepted at checkout. Keep in sync with
// PAYMENT_TYPES in backend/app/schemas/purchase.py.
export const PAYMENT_TYPES = [
  { value: 'credit_card', label: 'Credit Card' },
  { value: 'debit_card', label: 'Debit Card' },
  { value: 'cash', label: 'Cash' },
];

export const DEFAULT_PAYMENT_TYPE = 'credit_card';

export const paymentLabel = (value) =>
  PAYMENT_TYPES.find((t) => t.value === value)?.label ?? (value || '').replace(/_/g, ' ');
