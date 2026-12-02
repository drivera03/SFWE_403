import { api } from './api';

export const MACHINE_RESULTS_ROLES = ['technician', 'lab_technician', 'lab_manager', 'manager'];
export const canUploadMachineResults = (role) => MACHINE_RESULTS_ROLES.includes(role?.toLowerCase());

export async function ingestMachineResults(file, source, messageId) {
  const form = new FormData();
  form.append('file', file);
  form.append('source', source.trim());
  if (messageId.trim()) form.append('message_id', messageId.trim());
  // Override the shared JSON default; Axios/browser supplies the multipart boundary.
  const response = await api.post('/machine-results/ingest', form, {
    headers: { 'Content-Type': undefined },
  });
  return response.data;
}
