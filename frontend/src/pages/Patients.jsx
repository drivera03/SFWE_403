import { useState } from 'react';
import PatientList from '../components/PatientList';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import { createPatient } from '../services/patients';
import { useAuth } from '../hooks/useAuth';
import '../styles/landing.css';
import '../styles/patients.css';

// Roles allowed to create patients per MVP 1 matrix
const CREATE_ROLES = [
  'lab_manager',
  'manager',
  'specimen_collector',
  'lab_technician',
  'technician',
  'pathologist',
  'cashier',
  'billing',
];

export default function Patients() {
  const { user: currentUser } = useAuth();
  const [isRegisterOpen, setIsRegisterOpen] = useState(false);
  const [selectedPatient, setSelectedPatient] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [registerError, setRegisterError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [newPatient, setNewPatient] = useState({
    first_name: '',
    last_name: '',
    date_of_birth: '',
    sex: '',
    phone: '',
    email: '',
    address: '',
    insurance_provider: '',
    policy_number: '',
  });

  const userRole = (currentUser?.role || '').toLowerCase();
  const canCreate = !currentUser || CREATE_ROLES.includes(userRole);
  // ConOps 6.1.5: specimen collectors or lab managers may remove patients
  const canDelete = ['lab_manager', 'specimen_collector'].includes(userRole);

  const handleOpenRecord = (patient) => {
    setSelectedPatient(patient);
  };

  const handleCreateSubmit = async (e) => {
    e.preventDefault();
    setRegisterError('');
    setIsSubmitting(true);
    try {
      await createPatient({
        first_name: newPatient.first_name.trim(),
        last_name: newPatient.last_name.trim(),
        date_of_birth: newPatient.date_of_birth,
        sex: newPatient.sex.trim() || null,
        phone: newPatient.phone.trim() || null,
        email: newPatient.email.trim() || null,
        address: newPatient.address.trim() || null,
        insurance_provider: newPatient.insurance_provider.trim() || null,
        policy_number: newPatient.policy_number.trim() || null,
      });
      setIsRegisterOpen(false);
      setNewPatient({
        first_name: '',
        last_name: '',
        date_of_birth: '',
        sex: '',
        phone: '',
        email: '',
        address: '',
        insurance_provider: '',
        policy_number: '',
      });
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setRegisterError(err.message || 'Failed to register patient');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="patient-page">
      <Navbar />

      {/* Main Content Area */}
      <main>
        <PatientList
          key={refreshKey}
          canCreate={canCreate}
          canDelete={canDelete}
          onOpen={handleOpenRecord}
          onCreate={() => setIsRegisterOpen(true)}
          useMockFallback={false}
        />
      </main>

      {/* Register Patient Modal */}
      {isRegisterOpen && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="register-modal-title"
        >
          <div className="modal-card">
            <div className="modal-header">
              <h2 id="register-modal-title">Register New Patient</h2>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setIsRegisterOpen(false)}
                aria-label="Close dialog"
              >
                &times;
              </button>
            </div>
            <form onSubmit={handleCreateSubmit}>
              <div className="modal-body">
                <div className="form-row">
                  <div className="form-group">
                    <label htmlFor="patient-first-name">First Name</label>
                    <input
                      id="patient-first-name"
                      type="text"
                      required
                      placeholder="Jane"
                      value={newPatient.first_name}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, first_name: e.target.value })
                      }
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="patient-last-name">Last Name</label>
                    <input
                      id="patient-last-name"
                      type="text"
                      required
                      placeholder="Doe"
                      value={newPatient.last_name}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, last_name: e.target.value })
                      }
                    />
                  </div>
                </div>

                <div className="form-row">
                  <div className="form-group">
                    <label htmlFor="patient-dob">Date of Birth</label>
                    <input
                      id="patient-dob"
                      type="date"
                      required
                      value={newPatient.date_of_birth}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, date_of_birth: e.target.value })
                      }
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="patient-sex">Sex</label>
                    <select
                      id="patient-sex"
                      value={newPatient.sex}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, sex: e.target.value })
                      }
                    >
                      <option value="">Select Sex</option>
                      <option value="Male">Male</option>
                      <option value="Female">Female</option>
                      <option value="Other">Other</option>
                    </select>
                  </div>
                </div>

                <div className="form-group">
                  <label htmlFor="patient-address">Address</label>
                  <input
                    id="patient-address"
                    type="text"
                    placeholder="1234 Main St, City, State ZIP"
                    value={newPatient.address}
                    onChange={(e) =>
                      setNewPatient({ ...newPatient, address: e.target.value })
                    }
                  />
                </div>

                <div className="form-row">
                  <div className="form-group">
                    <label htmlFor="patient-phone">Phone (Optional)</label>
                    <input
                      id="patient-phone"
                      type="tel"
                      placeholder="555-0100"
                      value={newPatient.phone}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, phone: e.target.value })
                      }
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="patient-email">Email (Optional)</label>
                    <input
                      id="patient-email"
                      type="email"
                      placeholder="patient@example.com"
                      value={newPatient.email}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, email: e.target.value })
                      }
                    />
                  </div>
                </div>

                {/* ConOps 6.1.4: patient accounts store insurance information. */}
                <div className="form-row">
                  <div className="form-group">
                    <label htmlFor="patient-insurance-provider">Insurance Provider (Optional)</label>
                    <input
                      id="patient-insurance-provider"
                      type="text"
                      maxLength={100}
                      placeholder="e.g. Acme Health"
                      value={newPatient.insurance_provider}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, insurance_provider: e.target.value })
                      }
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="patient-policy-number">Policy Number (Optional)</label>
                    <input
                      id="patient-policy-number"
                      type="text"
                      maxLength={100}
                      placeholder="e.g. POL-12345"
                      value={newPatient.policy_number}
                      onChange={(e) =>
                        setNewPatient({ ...newPatient, policy_number: e.target.value })
                      }
                    />
                  </div>
                </div>

                {registerError && (
                  <div
                    style={{
                      color: '#b91c1c',
                      fontSize: '0.85rem',
                      background: '#fef2f2',
                      padding: '8px 12px',
                      borderRadius: '6px',
                    }}
                  >
                    {registerError}
                  </div>
                )}

                <div className="modal-actions">
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setIsRegisterOpen(false)}
                    disabled={isSubmitting}
                  >
                    Cancel
                  </button>
                  <button type="submit" className="btn-register" disabled={isSubmitting}>
                    {isSubmitting ? 'Registering...' : 'Submit Registration'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Record Preview Drawer / Modal */}
      {selectedPatient && (
        <div className="modal-overlay" role="dialog" aria-modal="true">
          <div className="modal-card">
            <div className="modal-header">
              <h2>Patient Record #{selectedPatient.id}</h2>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setSelectedPatient(null)}
              >
                &times;
              </button>
            </div>
            <div className="modal-body">
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: '12px',
                  background: '#f8fafc',
                  padding: '16px',
                  borderRadius: '8px',
                  fontSize: '0.9rem',
                }}
              >
                <div>
                  <strong>Name:</strong> {selectedPatient.last_name}, {selectedPatient.first_name}
                </div>
                <div>
                  <strong>Patient ID:</strong> {selectedPatient.patient_number}
                </div>
                <div>
                  <strong>DOB:</strong> {selectedPatient.date_of_birth}
                </div>
                <div>
                  <strong>Sex:</strong> {selectedPatient.sex || 'Not specified'}
                </div>
                <div style={{ gridColumn: 'span 2' }}>
                  <strong>Address:</strong> {selectedPatient.address || 'None on file'}
                </div>
                {selectedPatient.phone && (
                  <div>
                    <strong>Phone:</strong> {selectedPatient.phone}
                  </div>
                )}
                {selectedPatient.email && (
                  <div>
                    <strong>Email:</strong> {selectedPatient.email}
                  </div>
                )}
              </div>
              <div
                className="modal-actions"
                style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end', marginTop: '16px' }}
              >
                <Link
                  to={`/patients/${selectedPatient.id}`}
                  className="btn-register"
                  style={{ textDecoration: 'none', fontSize: '0.875rem', padding: '8px 14px' }}
                >
                  Full Details &rarr;
                </Link>
                <Link
                  to={`/patients/${selectedPatient.id}/tests/new`}
                  className="btn-register"
                  style={{
                    textDecoration: 'none',
                    fontSize: '0.875rem',
                    padding: '8px 14px',
                    background: '#059669',
                  }}
                >
                  + New Test Intake
                </Link>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setSelectedPatient(null)}
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
