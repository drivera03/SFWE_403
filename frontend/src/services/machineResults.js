import { api } from './api';

// Analyzer results an import could not apply to a test (unmatched or duplicate).
export const getMachineResultFailures = async ({ status = 'open', reason } = {}) => {
  const params = { status };
  if (reason) params.reason = reason;
  const res = await api.get('/machine-results/failures', { params });
  return Array.isArray(res.data) ? res.data : [];
};

export const getMachineResultFailureCounts = async () => {
  const res = await api.get('/machine-results/failures/counts');
  return res.data;
};

export const resolveMachineResultFailure = async (failureId, note) => {
  const res = await api.post(`/machine-results/failures/${failureId}/resolve`, { note: note || null });
  return res.data;
};

// Fired after a failure is resolved so the navbar count refreshes right away.
export const MACHINE_RESULTS_CHANGED_EVENT = 'clms:machine-results-changed';

export const announceMachineResultsChanged = () => {
  window.dispatchEvent(new Event(MACHINE_RESULTS_CHANGED_EVENT));
};
