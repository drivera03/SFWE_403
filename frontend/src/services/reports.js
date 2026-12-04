import { api } from './api';

const dateParams = ({ start_date, end_date }) => ({
  ...(start_date && { start_date }),
  ...(end_date && { end_date }),
});

export async function getReportAuditSummary(range, signal) {
  const { data } = await api.get('/audit-log', {
    params: { ...dateParams(range), limit: 1, offset: 0 }, signal,
  });
  return data.total;
}

export async function downloadComplianceReport(range) {
  try {
    const { data } = await api.get('/reports/compliance', {
      params: dateParams(range), responseType: 'blob',
    });
    const url = URL.createObjectURL(data);
    const link = document.createElement('a');
    link.href = url;
    link.download = `compliance-report_${range.start_date || 'beginning'}_${range.end_date || 'latest'}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    // Axios returns error bodies as blobs when responseType is blob.
    if (error.response?.data instanceof Blob) {
      try { error.response.data = JSON.parse(await error.response.data.text()); }
      catch { /* Use the standard fallback for non-JSON responses. */ }
    }
    throw error;
  }
}
