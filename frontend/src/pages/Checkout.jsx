import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import CheckoutForm from '../components/CheckoutForm';
import { getPatients } from '../services/patients';
import { getPatientTests, listPurchases, apiErrorMessage } from '../services/tests';
import { canCheckout, formatMoney, priceForTest } from '../utils/pricing';
import { paymentLabel } from '../utils/payment';
import '../styles/patients.css';

const panelStyle = {
  background: '#ffffff',
  border: '1px solid #e2e8f0',
  borderRadius: '10px',
  padding: '16px',
  boxShadow: '0 1px 2px rgba(15, 23, 42, 0.06)',
};

const panelTitle = { margin: '0 0 12px', fontSize: '1rem', color: '#0f172a', fontWeight: 700 };

const patientName = (p) => `${p.first_name ?? ''} ${p.last_name ?? ''}`.trim() || p.name || `Patient #${p.id}`;

// Standalone point-of-sale register (SXFT5-206 to SXFT5-209).
export default function Checkout() {
  const { currentUser } = useAuth() || {};
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [patients, setPatients] = useState([]);
  const [patientsError, setPatientsError] = useState('');
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState(() => {
    const fromUrl = Number(searchParams.get('patient'));
    return Number.isInteger(fromUrl) && fromUrl > 0 ? fromUrl : null;
  });

  // Tests are stored with the patient they belong to so a stale response is never shown.
  const [testsState, setTestsState] = useState({ patientId: null, tests: [], error: '' });
  const [items, setItems] = useState([]);
  const [recent, setRecent] = useState({ key: undefined, rows: [], error: '' });

  const allowed = canCheckout(currentUser?.role);

  useEffect(() => {
    if (!allowed) return undefined;
    let ignore = false;
    getPatients()
      .then((data) => {
        if (!ignore) setPatients(Array.isArray(data) ? data : []);
      })
      .catch(() => {
        if (!ignore) setPatientsError('Could not load patients.');
      });
    return () => {
      ignore = true;
    };
  }, [allowed]);

  useEffect(() => {
    if (!allowed || selectedId == null) return undefined;
    let ignore = false;
    getPatientTests(selectedId)
      .then((data) => {
        if (!ignore) setTestsState({ patientId: selectedId, tests: Array.isArray(data) ? data : [], error: '' });
      })
      .catch((err) => {
        if (!ignore) setTestsState({ patientId: selectedId, tests: [], error: apiErrorMessage(err, 'Could not load tests.') });
      });
    return () => {
      ignore = true;
    };
  }, [allowed, selectedId]);

  useEffect(() => {
    if (!allowed) return undefined;
    let ignore = false;
    listPurchases(selectedId)
      .then((data) => {
        if (!ignore) setRecent({ key: selectedId, rows: Array.isArray(data) ? data.slice(0, 10) : [], error: '' });
      })
      .catch((err) => {
        if (ignore) return;
        const msg = err?.response?.status === 403
          ? 'You do not have permission to view purchases.'
          : apiErrorMessage(err, 'Could not load recent transactions.');
        setRecent({ key: selectedId, rows: [], error: msg });
      });
    return () => {
      ignore = true;
    };
  }, [allowed, selectedId]);

  const selectedPatient = useMemo(
    () => patients.find((p) => p.id === selectedId) || null,
    [patients, selectedId]
  );

  const filteredPatients = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return patients.slice(0, 8);
    return patients
      .filter((p) => patientName(p).toLowerCase().includes(q) || String(p.id) === q.replace('#', ''))
      .slice(0, 8);
  }, [patients, search]);

  const testsLoaded = selectedId != null && testsState.patientId === selectedId;
  const tests = testsLoaded ? testsState.tests : [];
  const cartTestIds = new Set(items.filter((it) => it.test_id).map((it) => it.test_id));

  const selectPatient = (id) => {
    if (id === selectedId) return;
    setSelectedId(id);
    setSearch('');
    // Tests belong to one patient, so drop them from the cart when switching.
    setItems((prev) => prev.filter((it) => !it.test_id));
  };

  const addTest = (test) => {
    if (cartTestIds.has(test.id)) return;
    setItems((prev) => [
      ...prev,
      { description: test.test_name, amount: priceForTest(test.test_name).toFixed(2), test_id: test.id },
    ]);
  };

  const handleComplete = (receipt) => {
    navigate(`/purchases/${receipt.id}/receipt`);
  };

  if (!allowed) {
    return (
      <div style={{ maxWidth: '640px', margin: '32px auto', padding: '0 16px' }}>
        <h2 style={{ color: '#0f172a' }}>Checkout</h2>
        <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '6px' }}>
          You do not have permission to use checkout. Cashier, billing, or manager role required.
        </div>
      </div>
    );
  }

  return (
    <div style={{ width: '100%', maxWidth: '1280px', margin: '24px auto', padding: '0 16px', boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '16px' }}>
        <span style={{ fontSize: '1.5rem' }}>🧾</span>
        <h2 style={{ margin: 0, color: '#0f172a' }}>Point of Sale Checkout</h2>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
          gap: '16px',
          alignItems: 'start',
        }}
      >
        {/* Customer & tests */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <section style={panelStyle}>
            <h3 style={panelTitle}>Customer</h3>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '10px 12px', marginBottom: '12px' }}>
              <div>
                <div style={{ fontSize: '0.75rem', color: '#64748b' }}>Selected</div>
                <div style={{ fontWeight: 700, color: '#0f172a' }}>
                  {selectedPatient
                    ? `${patientName(selectedPatient)} (ID: #${selectedPatient.id})`
                    : selectedId != null
                      ? `Patient #${selectedId}`
                      : 'Walk-In / Self-Pay'}
                </div>
              </div>
              {selectedId != null && (
                <button
                  type="button"
                  onClick={() => selectPatient(null)}
                  style={{ background: 'none', border: '1px solid #cbd5e1', borderRadius: '6px', padding: '4px 10px', fontSize: '0.8rem', cursor: 'pointer', color: '#334155' }}
                >
                  Use walk-in
                </button>
              )}
            </div>

            <input
              type="search"
              placeholder="Search patients by name or ID"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', fontSize: '0.9rem', boxSizing: 'border-box', marginBottom: '8px' }}
            />
            {patientsError && <div style={{ color: '#b91c1c', fontSize: '0.85rem' }}>{patientsError}</div>}
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, maxHeight: '240px', overflowY: 'auto' }}>
              {filteredPatients.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    onClick={() => selectPatient(p.id)}
                    style={{
                      width: '100%',
                      textAlign: 'left',
                      padding: '8px 10px',
                      border: 'none',
                      borderBottom: '1px solid #f1f5f9',
                      background: p.id === selectedId ? '#ecfdf5' : 'transparent',
                      cursor: 'pointer',
                      fontSize: '0.88rem',
                      color: '#0f172a',
                    }}
                  >
                    <strong>{patientName(p)}</strong>{' '}
                    <span style={{ color: '#64748b' }}>#{p.id}</span>
                    {p.date_of_birth && <span style={{ color: '#64748b' }}> · DOB {p.date_of_birth}</span>}
                  </button>
                </li>
              ))}
              {!patientsError && filteredPatients.length === 0 && (
                <li style={{ fontSize: '0.85rem', color: '#64748b', padding: '8px 0' }}>No matching patients.</li>
              )}
            </ul>
          </section>

          {selectedId != null && (
            <section style={panelStyle}>
              <h3 style={panelTitle}>Patient Tests</h3>
              {!testsLoaded && <div style={{ fontSize: '0.85rem', color: '#64748b' }}>Loading tests...</div>}
              {testsLoaded && testsState.error && (
                <div style={{ color: '#b91c1c', fontSize: '0.85rem' }}>{testsState.error}</div>
              )}
              {testsLoaded && !testsState.error && tests.length === 0 && (
                <div style={{ fontSize: '0.85rem', color: '#64748b' }}>No tests on file for this patient.</div>
              )}
              <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                {tests.map((t) => {
                  const inCart = cartTestIds.has(t.id);
                  return (
                    <li key={t.id} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontWeight: 600, color: '#0f172a', fontSize: '0.88rem' }}>{t.test_name}</div>
                        <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                          {t.report_id}
                          {t.collection_datetime && ` · ${new Date(t.collection_datetime).toLocaleDateString()}`}
                          {t.status && ` · ${t.status}`}
                        </div>
                      </div>
                      <span style={{ fontSize: '0.85rem', color: '#334155' }}>{formatMoney(priceForTest(t.test_name))}</span>
                      <button
                        type="button"
                        onClick={() => addTest(t)}
                        disabled={inCart}
                        style={{
                          padding: '4px 10px',
                          borderRadius: '6px',
                          border: 'none',
                          background: inCart ? '#e2e8f0' : '#0284c7',
                          color: inCart ? '#64748b' : '#fff',
                          fontSize: '0.8rem',
                          fontWeight: 600,
                          cursor: inCart ? 'default' : 'pointer',
                        }}
                      >
                        {inCart ? 'Added' : 'Add'}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </div>

        {/* Cart */}
        <section style={panelStyle}>
          <h3 style={panelTitle}>Cart &amp; Payment</h3>
          <CheckoutForm
            patient={selectedPatient}
            items={items}
            setItems={setItems}
            onComplete={handleComplete}
          />
        </section>

        {/* Recent transactions */}
        <section style={panelStyle}>
          <h3 style={panelTitle}>
            Recent Transactions{selectedId != null ? ' (this patient)' : ''}
          </h3>
          {recent.key !== selectedId && <div style={{ fontSize: '0.85rem', color: '#64748b' }}>Loading...</div>}
          {recent.key === selectedId && recent.error && (
            <div style={{ color: '#b91c1c', fontSize: '0.85rem' }}>{recent.error}</div>
          )}
          {recent.key === selectedId && !recent.error && recent.rows.length === 0 && (
            <div style={{ fontSize: '0.85rem', color: '#64748b' }}>No transactions yet.</div>
          )}
          {recent.key === selectedId && (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
              {recent.rows.map((r) => (
                <li key={r.id} style={{ padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px' }}>
                    <Link to={`/purchases/${r.id}/receipt`} style={{ color: '#0284c7', fontWeight: 600, fontSize: '0.85rem' }}>
                      {r.receipt_number}
                    </Link>
                    <strong style={{ fontSize: '0.85rem', color: '#0f172a' }}>{formatMoney(r.total)}</strong>
                  </div>
                  <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                    {r.patient_name || 'Walk-In'} · {paymentLabel(r.payment_method)} ·{' '}
                    {new Date(r.created_at).toLocaleString()}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
