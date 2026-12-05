import { useEffect, useMemo, useState } from 'react';
import PortalNavbar from '../components/PortalNavbar';
import { CriticalBadge } from '../components/CriticalResult';
import { getProviderPatients, getProviderTests, portalErrorMessage } from '../services/portal';
import { formatDate, formatRange, formatResult, patientName, statusClass } from '../utils/portalFormat';

const STATUS_OPTIONS = [
  { value: '', label: 'All statuses' },
  { value: 'pending', label: 'Pending' },
  { value: 'completed', label: 'Completed' },
  { value: 'validated', label: 'Validated' },
];

// Provider portal: tests and exams for the signed-in physician's patients only.
export default function ProviderPortal() {
  const [patients, setPatients] = useState([]);
  const [tests, setTests] = useState([]);
  const [patientId, setPatientId] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let ignore = false;
    getProviderPatients()
      .then((data) => {
        if (!ignore) setPatients(data);
      })
      .catch((err) => {
        if (!ignore) setError(portalErrorMessage(err, 'Unable to load your patients.'));
      });
    return () => {
      ignore = true;
    };
  }, []);

  useEffect(() => {
    let ignore = false;
    getProviderTests({ patientId, status })
      .then((data) => {
        if (!ignore) {
          setTests(data);
          setError('');
        }
      })
      .catch((err) => {
        if (!ignore) setError(portalErrorMessage(err, 'Unable to load tests.'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [patientId, status]);

  // Show the spinner while the newly filtered list loads.
  const changeFilter = (setter) => (e) => {
    setLoading(true);
    setter(e.target.value);
  };

  const namesById = useMemo(
    () => Object.fromEntries(patients.map((p) => [p.id, patientName(p)])),
    [patients]
  );

  return (
    <>
      <PortalNavbar />
      <div className="page-container">
        <div className="detail-header-card">
          <div className="header-meta">
            <div className="header-text-block">
              <div className="header-title-row">
                <h1 className="patient-full-name">My Patients&apos; Tests</h1>
                <span className="badge badge-neutral">
                  {patients.length} Patient{patients.length !== 1 ? 's' : ''}
                </span>
              </div>
              <p className="patient-sub-meta">
                Patients you have ordered tests for, with their full lab history.
              </p>
            </div>
          </div>
        </div>

        <div className="search-filter-bar" style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <label htmlFor="provider-patient-filter" className="sr-only">Patient</label>
          <select
            id="provider-patient-filter"
            className="form-input"
            style={{ width: 'auto', padding: '0.5rem 0.8rem', fontSize: '0.88rem' }}
            value={patientId}
            onChange={changeFilter(setPatientId)}
          >
            <option value="">All patients</option>
            {patients.map((p) => (
              <option key={p.id} value={p.id}>{patientName(p)}</option>
            ))}
          </select>
          <label htmlFor="provider-status-filter" className="sr-only">Status</label>
          <select
            id="provider-status-filter"
            className="form-input"
            style={{ width: 'auto', padding: '0.5rem 0.8rem', fontSize: '0.88rem' }}
            value={status}
            onChange={changeFilter(setStatus)}
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </div>

        {error ? (
          <div className="error-card">
            <h2 className="error-title">Unable to Load Tests</h2>
            <p className="error-desc">{error}</p>
          </div>
        ) : loading ? (
          <div className="loading-card">
            <div className="spinner-large" />
            <p className="loading-text">Loading tests...</p>
          </div>
        ) : tests.length === 0 ? (
          <div className="not-found-card" style={{ marginTop: '1rem' }}>
            <h2 className="not-found-title">No Tests Found</h2>
            <p className="not-found-desc">
              {patients.length === 0
                ? 'Tests you order will appear here.'
                : 'No tests match the current filters.'}
            </p>
          </div>
        ) : (
          <div className="table-card">
            <table className="tests-table" id="provider-tests-table">
              <thead>
                <tr>
                  <th>Patient</th>
                  <th>Test</th>
                  <th>Status</th>
                  <th>Collected</th>
                  <th>Result</th>
                  <th>Reference range</th>
                  <th>Ordered by</th>
                </tr>
              </thead>
              <tbody>
                {tests.map((test) => (
                  <tr key={test.id} className={test.is_critical ? 'test-row-critical' : undefined}>
                    <td>{namesById[test.patient_id] || `Patient #${test.patient_id}`}</td>
                    <td>
                      <div className="test-name-cell">
                        <span className="font-semibold">{test.test_name}</span>
                        {test.is_critical && <CriticalBadge size="sm" />}
                      </div>
                    </td>
                    <td><span className={`status-pill ${statusClass(test.status)}`}>{test.status}</span></td>
                    <td>{formatDate(test.collection_datetime)}</td>
                    <td>{formatResult(test) ?? '—'}</td>
                    <td>{formatRange(test)}</td>
                    <td>{test.physician?.name || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
