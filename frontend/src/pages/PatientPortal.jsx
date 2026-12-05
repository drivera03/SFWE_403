import { useEffect, useState } from 'react';
import PortalNavbar from '../components/PortalNavbar';
import { getMyRecord, getMyTests, portalErrorMessage } from '../services/portal';
import { formatDate, formatRange, formatResult, patientName, statusClass } from '../utils/portalFormat';

// Patient portal: the signed-in patient's own record and tests only.
export default function PatientPortal() {
  const [record, setRecord] = useState(null);
  const [tests, setTests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let ignore = false;
    Promise.all([getMyRecord(), getMyTests()])
      .then(([me, myTests]) => {
        if (ignore) return;
        setRecord(me);
        setTests(myTests);
      })
      .catch((err) => {
        if (!ignore) setError(portalErrorMessage(err, 'Unable to load your records.'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, []);

  return (
    <>
      <PortalNavbar />
      <div className="page-container">
        {loading ? (
          <div className="loading-card">
            <div className="spinner-large" />
            <p className="loading-text">Loading your records...</p>
          </div>
        ) : error ? (
          <div className="error-card">
            <h2 className="error-title">Unable to Load Your Records</h2>
            <p className="error-desc">{error}</p>
          </div>
        ) : (
          <>
            <div className="detail-header-card">
              <div className="header-meta">
                <div className="header-text-block">
                  <div className="header-title-row">
                    <h1 className="patient-full-name">{patientName(record)}</h1>
                    <span className="badge badge-neutral">
                      {tests.length} Test{tests.length !== 1 ? 's' : ''}
                    </span>
                  </div>
                  <p className="patient-sub-meta">
                    Date of birth: <strong>{record.dob || '—'}</strong>
                    {record.phone && <> • Phone: <strong>{record.phone}</strong></>}
                    {record.email && <> • Email: <strong>{record.email}</strong></>}
                  </p>
                  {(record.insurance_provider || record.address) && (
                    <p className="patient-sub-meta">
                      {record.address && <>Address: <strong>{record.address}</strong></>}
                      {record.address && record.insurance_provider && ' • '}
                      {record.insurance_provider && (
                        <>Insurance: <strong>{record.insurance_provider}</strong>
                          {record.policy_number && <> ({record.policy_number})</>}</>
                      )}
                    </p>
                  )}
                </div>
              </div>
            </div>

            {tests.length === 0 ? (
              <div className="not-found-card" style={{ marginTop: '1rem' }}>
                <h2 className="not-found-title">No Lab Tests Yet</h2>
                <p className="not-found-desc">Tests ordered for you will appear here.</p>
              </div>
            ) : (
              <div className="table-card">
                <table className="tests-table" id="my-tests-table">
                  <thead>
                    <tr>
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
                        <td className="font-semibold">{test.test_name}</td>
                        <td><span className={`status-pill ${statusClass(test.status)}`}>{test.status}</span></td>
                        <td>{formatDate(test.collection_datetime)}</td>
                        <td>
                          {test.results_available
                            ? formatResult(test) ?? '—'
                            : <span style={{ color: 'var(--text-dim)' }}>Awaiting lab review</span>}
                        </td>
                        <td>{formatRange(test)}</td>
                        <td>{test.physician?.name || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
}
