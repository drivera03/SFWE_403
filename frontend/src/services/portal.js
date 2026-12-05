import { api } from './api';

// The backend works out whose records these are from the signed-in account,
// so none of these calls take a patient ID that could point at someone else.

export const getMyRecord = async () => (await api.get('/patient-portal/me')).data;

export const getMyTests = async () => (await api.get('/patient-portal/me/tests')).data;

export const getProviderPatients = async () => (await api.get('/providers/me/patients')).data;

export const getProviderTests = async ({ patientId, status } = {}) => {
  const params = {};
  if (patientId) params.patient_id = patientId;
  if (status) params.status = status;
  return (await api.get('/providers/me/tests', { params })).data;
};

export function portalErrorMessage(err, fallback) {
  const detail = err?.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}
