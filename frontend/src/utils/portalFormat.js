export const formatDate = (value) =>
  value
    ? new Date(value).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })
    : '—';

export const statusClass = (status) => {
  const s = (status || '').toLowerCase();
  if (s === 'completed') return 'status-completed';
  if (s === 'validated') return 'status-validated';
  return 'status-pending';
};

export function formatResult(test) {
  if (test.result_numeric != null) return `${test.result_numeric}${test.units ? ` ${test.units}` : ''}`;
  if (test.result_text) return test.result_text;
  return null;
}

export function formatRange(test) {
  if (test.reference_range_text) return test.reference_range_text;
  if (test.reference_range_low != null || test.reference_range_high != null) {
    return `${test.reference_range_low ?? ''}–${test.reference_range_high ?? ''}${test.units ? ` ${test.units}` : ''}`;
  }
  return '—';
}

export const patientName = (p) =>
  p ? p.name || [p.first_name, p.last_name].filter(Boolean).join(' ') || `Patient #${p.id}` : '—';
