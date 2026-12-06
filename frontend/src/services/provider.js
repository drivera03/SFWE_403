import { api } from './api';

// Provider (physician) test view. The backend returns every test for the
// signed-in physician's patients (patients they have ordered at least one test
// for), including tests other physicians ordered (ordered_by_me = false). Values are shown once a result is in
// ("preliminary") and marked "final" after pathologist validation.
export const getProviderProfile = async () => {
  const res = await api.get('/provider/me');
  return res.data;
};

export const getProviderPatients = async () => {
  const res = await api.get('/provider/patients');
  return Array.isArray(res.data) ? res.data : [];
};

export const getProviderTests = async (patientId) => {
  const res = await api.get('/provider/tests', {
    params: patientId != null ? { patient_id: patientId } : undefined,
  });
  return Array.isArray(res.data) ? res.data : [];
};

export const getProviderTest = async (testId) => {
  const res = await api.get(`/provider/tests/${testId}`);
  return res.data;
};

export const PROVIDER_ROLE = 'physician';
export const isProviderRole = (role) => (role || '').toLowerCase() === PROVIDER_ROLE;

export const REPORT_STATUS_LABELS = {
  final: 'Final',
  preliminary: 'Preliminary',
  pending: 'Pending',
};

export const SAMPLE_LABELS = { blood: 'Blood', urine: 'Urine', tissue: 'Tissue', other: 'Other' };

export const isAbnormal = (test) => test?.flag === 'high' || test?.flag === 'low';
