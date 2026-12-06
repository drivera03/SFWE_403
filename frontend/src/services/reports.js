import { api } from './api';

const dateParams = ({ start_date, end_date }) => ({
  ...(start_date && { start_date }),
  ...(end_date && { end_date }),
});

// Financial & inventory endpoints require explicit YYYY-MM-DD start and end.
const requiredDateRange = ({ start_date, end_date }) => ({
  start: start_date || '2000-01-01',
  end: end_date || new Date().toISOString().slice(0, 10),
});

// Operational accepts either both dates or neither.
const optionalDateRange = ({ start_date, end_date }) => {
  if (!start_date && !end_date) return {};
  return requiredDateRange({ start_date, end_date });
};

/**
 * Parse RFC-4180 CSV text (handles quoted fields, escaped quotes, and CRLF/LF).
 */
export function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          cell += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        cell += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      row.push(cell);
      cell = '';
    } else if (ch === '\r') {
      if (text[i + 1] === '\n') i += 1;
      row.push(cell);
      rows.push(row);
      row = [];
      cell = '';
    } else if (ch === '\n') {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = '';
    } else {
      cell += ch;
    }
  }

  if (cell.length > 0 || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }

  if (rows.length === 0) return { headers: [], records: [], rawCsv: text };
  const [headers, ...body] = rows;
  const records = body
    .filter((r) => r.some((val) => val !== ''))
    .map((r) => {
      const obj = {};
      headers.forEach((h, idx) => {
        obj[h] = r[idx] ?? '';
      });
      return obj;
    });
  return { headers, records, rawCsv: text };
}

/**
 * Trigger a client-side CSV file download for tabular report exports.
 */
export function downloadCsvFile(filename, headers, rows) {
  const escapeCell = (val) => {
    const str = val === null || val === undefined ? '' : String(val);
    if (/[",\r\n]/.test(str)) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  };
  const csvContent = [
    headers.map(escapeCell).join(','),
    ...rows.map((r) => r.map(escapeCell).join(',')),
  ].join('\r\n');

  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function getReportAuditSummary(range, signal) {
  const { data } = await api.get('/audit-log', {
    params: { ...dateParams(range), limit: 1, offset: 0 },
    signal,
  });
  return data.total;
}

export async function getFinancialReport(range, signal) {
  const { data } = await api.get('/reports/financial', {
    params: requiredDateRange(range),
    signal,
  });
  return data;
}

export async function getInventoryReport(range, signal) {
  const { data } = await api.get('/reports/inventory', {
    params: requiredDateRange(range),
    signal,
  });
  return data;
}

export async function getOperationalReport(range, signal) {
  const { data } = await api.get('/reports/operational', {
    params: optionalDateRange(range),
    signal,
  });
  return data;
}

export async function getComplianceReportPreview(range, signal) {
  const { data } = await api.get('/reports/compliance', {
    params: dateParams(range),
    responseType: 'text',
    signal,
  });
  return parseCsv(typeof data === 'string' ? data : String(data || ''));
}

export async function downloadComplianceReport(range) {
  try {
    const { data } = await api.get('/reports/compliance', {
      params: dateParams(range),
      responseType: 'blob',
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
      try {
        error.response.data = JSON.parse(await error.response.data.text());
      } catch {
        /* Use the standard fallback for non-JSON responses. */
      }
    }
    throw error;
  }
}

export async function getAuditTrail(params = {}, signal) {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== null && value !== undefined)
  );
  const { data } = await api.get('/audit-log', {
    params: { tz_offset: new Date().getTimezoneOffset(), ...cleaned },
    signal,
  });
  return data;
}
