import { api } from './api';

// Patient results portal. The backend returns only the signed-in patient's own
// tests, and withholds values until a result is validated.
export const getPortalProfile = async () => {
  const res = await api.get('/portal/me');
  return res.data;
};

export const getPortalResults = async () => {
  const res = await api.get('/portal/results');
  return Array.isArray(res.data) ? res.data : [];
};

export const getPortalResult = async (testId) => {
  const res = await api.get(`/portal/results/${testId}`);
  return res.data;
};

export const PATIENT_ROLE = 'patient';
export const isPatientRole = (role) => (role || '').toLowerCase() === PATIENT_ROLE;

// "120 mg/dL", "Negative", or null when nothing has been released.
export const formatResultValue = (result) => {
  if (!result?.released) return null;
  if (result.result_numeric != null) {
    return `${result.result_numeric}${result.units ? ` ${result.units}` : ''}`;
  }
  return result.result_text || null;
};

export const formatReferenceRange = (result) => {
  const { reference_range_low: low, reference_range_high: high, reference_range_text: text, units } = result || {};
  const unit = units ? ` ${units}` : '';
  if (low != null && high != null) return `${low} – ${high}${unit}`;
  if (low != null) return `≥ ${low}${unit}`;
  if (high != null) return `≤ ${high}${unit}`;
  return text || '—';
};

export const formatDate = (value) =>
  value ? new Date(value).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) : '—';

export const formatDateTime = (value) =>
  value
    ? new Date(value).toLocaleString(undefined, {
        year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
      })
    : '—';

// Date of birth is a plain date ("1990-04-12"); format it without a timezone shift.
export const formatPlainDate = (value) => {
  if (!value) return '—';
  const [y, m, d] = String(value).split('-').map(Number);
  if (!y || !m || !d) return String(value);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { year: 'numeric', month: 'long', day: 'numeric' });
};

export const FLAG_LABELS = { high: 'High', low: 'Low', normal: 'Normal' };
