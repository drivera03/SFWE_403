import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getActivityLogActions, getActivityLogUsers } from '../../services/activityLogs';
import { downloadCsvFile, getAuditTrail } from '../../services/reports';
import { apiErrorMessage } from '../../services/tests';

const PAGE_SIZES = [25, 50, 100];
const SEARCH_DELAY_MS = 300;
const RESOURCE_TYPES = [
  'patient',
  'test',
  'inventory',
  'purchase',
  'user',
  'instrument',
  'machine_result',
];

const formatAction = (action) => {
  if (!action) return '—';
  const words = action.replace(/_/g, ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
};

const formatUser = (user) => user.username || user.email || `User #${user.id}`;

const formatDetails = (details) => {
  if (details === null || details === undefined || details === '') return '—';
  if (typeof details !== 'object') return String(details);
  return Object.entries(details)
    .map(([key, value]) => `${key.replace(/_/g, ' ')}: ${Array.isArray(value) ? value.join(', ') : value ?? '—'}`)
    .join(' • ');
};

const formatTimestamp = (ts) =>
  new Date(ts).toLocaleString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    second: '2-digit',
  });

export default function AuditTrailView({ range, refreshTick = 0 }) {
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [action, setAction] = useState('');
  const [userId, setUserId] = useState('');
  const [resourceType, setResourceType] = useState('');
  const [limit, setLimit] = useState(25);
  const [page, setPage] = useState(0);
  const [reload, setReload] = useState(0);

  const [actions, setActions] = useState([]);
  const [users, setUsers] = useState([]);

  const requestKey = JSON.stringify([
    range,
    refreshTick,
    debouncedSearch,
    action,
    userId,
    resourceType,
    limit,
    page,
    reload,
  ]);
  const [state, setState] = useState({
    key: '',
    total: 0,
    items: [],
    error: '',
  });

  const loading = state.key !== requestKey;
  const { total, items, error } = state;

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(0);
    }, SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let ignore = false;
    Promise.all([getActivityLogActions(), getActivityLogUsers()])
      .then(([actionList, userList]) => {
        if (!ignore) {
          setActions(Array.isArray(actionList) ? actionList : []);
          setUsers(Array.isArray(userList) ? userList : []);
        }
      })
      .catch(() => {});
    return () => {
      ignore = true;
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    getAuditTrail(
      {
        search: debouncedSearch,
        action,
        user_id: userId,
        resource_type: resourceType,
        start_date: range.start_date,
        end_date: range.end_date,
        limit,
        offset: page * limit,
      },
      controller.signal
    )
      .then((res) => {
        if (!controller.signal.aborted) {
          setState({
            key: requestKey,
            total: res.total ?? 0,
            items: Array.isArray(res.items) ? res.items : [],
            error: '',
          });
        }
      })
      .catch((err) => {
        if (controller.signal.aborted || err.code === 'ERR_CANCELED') return;
        setState({
          key: requestKey,
          total: 0,
          items: [],
          error: apiErrorMessage(err, 'Unable to load audit trail.'),
        });
      });

    return () => controller.abort();
  }, [
    range.start_date,
    range.end_date,
    debouncedSearch,
    action,
    userId,
    resourceType,
    limit,
    page,
    requestKey,
  ]);

  const totalPages = Math.max(1, Math.ceil(total / limit));
  const hasFilters = Boolean(search || action || userId || resourceType);

  const clearFilters = () => {
    setSearch('');
    setDebouncedSearch('');
    setAction('');
    setUserId('');
    setResourceType('');
    setPage(0);
  };

  const handleExportPageCsv = () => {
    const headers = ['ID', 'Timestamp', 'User', 'Email', 'Action', 'Resource Type', 'Resource ID', 'Details'];
    const rows = items.map((entry) => [
      entry.id,
      entry.timestamp,
      entry.user_id === null ? 'System' : entry.username || `User #${entry.user_id}`,
      entry.email || '',
      entry.action,
      entry.resource_type || '',
      entry.resource_id || '',
      formatDetails(entry.details),
    ]);
    downloadCsvFile(
      `audit-trail_${range.start_date || 'beginning'}_${range.end_date || 'latest'}_p${page + 1}.csv`,
      headers,
      rows
    );
  };

  return (
    <div className="reports-view-stack" id="audit-trail-view">
      <div className="reports-section-header">
        <div>
          <span className="reports-badge">SXFT5-226 • AUDIT TRAIL</span>
          <h2>System Audit Trail</h2>
          <p className="reports-note">
            Paginated security &amp; operational audit log powered by <code>GET /audit-log</code>.
            Total matching records: <strong>{total.toLocaleString()}</strong>
          </p>
        </div>
        <div className="reports-header-actions">
          <Link to="/activity-logs" className="reports-btn-link">
            Legacy Activity View →
          </Link>
          <button type="button" onClick={handleExportPageCsv} disabled={items.length === 0}>
            Export Page CSV
          </button>
        </div>
      </div>

      {/* Filters Panel */}
      <section className="reports-panel" aria-label="Audit trail filters">
        <div className="reports-audit-filters">
          <div className="reports-audit-field reports-audit-search">
            <label htmlFor="audit-search">Search</label>
            <input
              id="audit-search"
              type="search"
              placeholder="Search action, user, resource, details..."
              value={search}
              maxLength={200}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="reports-audit-field">
            <label htmlFor="audit-action">Action</label>
            <select
              id="audit-action"
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                setPage(0);
              }}
            >
              <option value="">All actions</option>
              {actions.map((name) => (
                <option key={name} value={name}>{formatAction(name)}</option>
              ))}
            </select>
          </div>

          <div className="reports-audit-field">
            <label htmlFor="audit-resource">Resource</label>
            <select
              id="audit-resource"
              value={resourceType}
              onChange={(e) => {
                setResourceType(e.target.value);
                setPage(0);
              }}
            >
              <option value="">All resources</option>
              {RESOURCE_TYPES.map((rt) => (
                <option key={rt} value={rt}>{formatAction(rt)}</option>
              ))}
            </select>
          </div>

          <div className="reports-audit-field">
            <label htmlFor="audit-user">User</label>
            <select
              id="audit-user"
              value={userId}
              onChange={(e) => {
                setUserId(e.target.value);
                setPage(0);
              }}
            >
              <option value="">All users</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {formatUser(u)} ({u.role})
                </option>
              ))}
            </select>
          </div>

          <div className="reports-audit-field reports-audit-size">
            <label htmlFor="audit-limit">Per page</label>
            <select
              id="audit-limit"
              value={limit}
              onChange={(e) => {
                setLimit(Number(e.target.value));
                setPage(0);
              }}
            >
              {PAGE_SIZES.map((sz) => (
                <option key={sz} value={sz}>{sz}</option>
              ))}
            </select>
          </div>

          {hasFilters && (
            <button type="button" onClick={clearFilters}>
              Clear filters
            </button>
          )}
        </div>
      </section>

      {error ? (
        <section className="reports-panel">
          <p role="alert" className="reports-error">{error}</p>
          <button type="button" onClick={() => setReload((n) => n + 1)}>Retry</button>
        </section>
      ) : (
        <section className="reports-panel" aria-busy={loading}>
          {items.length === 0 && !loading ? (
            <p className="reports-empty">
              {hasFilters
                ? 'No audit trail entries match the active search and filter criteria.'
                : 'No audit trail entries recorded in the applied date range.'}
            </p>
          ) : (
            <div className="reports-table-wrap">
              <table className="reports-table" style={{ opacity: loading ? 0.6 : 1 }}>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Timestamp</th>
                    <th>User</th>
                    <th>Action</th>
                    <th>Resource</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {loading && items.length === 0 ? (
                    <tr>
                      <td colSpan={6} style={{ textAlign: 'center' }}>Loading audit trail…</td>
                    </tr>
                  ) : (
                    items.map((entry) => (
                      <tr key={entry.id}>
                        <td><code>#{entry.id}</code></td>
                        <td style={{ whiteSpace: 'nowrap' }}>{formatTimestamp(entry.timestamp)}</td>
                        <td>
                          {entry.user_id === null ? (
                            <span className="reports-note">System</span>
                          ) : (
                            formatUser({ id: entry.user_id, username: entry.username, email: entry.email })
                          )}
                        </td>
                        <td>
                          <span className="reports-pill reports-pill-neutral">
                            {formatAction(entry.action)}
                          </span>
                        </td>
                        <td style={{ whiteSpace: 'nowrap' }}>
                          {entry.resource_type
                            ? `${entry.resource_type} #${entry.resource_id ?? '—'}`
                            : '—'}
                        </td>
                        <td className="reports-audit-details">{formatDetails(entry.details)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination Footer */}
          <div className="reports-pagination">
            <span className="reports-note">
              {total > 0
                ? `Showing ${page * limit + 1}–${Math.min((page + 1) * limit, total)} of ${total.toLocaleString()} entries (Page ${page + 1} of ${totalPages})`
                : '0 entries'}
            </span>
            <div className="reports-pagination-btns">
              <button
                type="button"
                disabled={page === 0 || loading}
                onClick={() => setPage((p) => p - 1)}
              >
                ← Previous
              </button>
              <button
                type="button"
                disabled={page + 1 >= totalPages || loading}
                onClick={() => setPage((p) => p + 1)}
              >
                Next →
              </button>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
