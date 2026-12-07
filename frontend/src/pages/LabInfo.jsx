import { useEffect, useState } from 'react';
import Navbar from '../components/Navbar';
import { useAuth } from '../hooks/useAuth';
import { getLabInfo, updateLabInfo } from '../services/labInfo';
import '../styles/patients.css';

// ConOps 6.1.1: the laboratory's name, website, address, owner, phone and hours.
// Lab managers edit them; other staff see them read-only.
const FIELDS = [
  { key: 'name', label: 'Laboratory name', required: true, maxLength: 200 },
  { key: 'owner', label: 'Owner', maxLength: 200 },
  { key: 'address', label: 'Address', maxLength: 255, full: true },
  { key: 'phone', label: 'Phone number', maxLength: 50, type: 'tel' },
  { key: 'website', label: 'Website', maxLength: 255, placeholder: 'https://' },
  { key: 'working_hours', label: 'Working hours', maxLength: 1000, full: true, multiline: true },
];
const EMPTY = Object.fromEntries(FIELDS.map((f) => [f.key, '']));

export default function LabInfo() {
  const { currentUser } = useAuth();
  const canEdit = ['lab_manager', 'manager'].includes((currentUser?.role || '').toLowerCase());
  const [form, setForm] = useState(EMPTY);
  const [updatedAt, setUpdatedAt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    let ignore = false;
    getLabInfo()
      .then((info) => {
        if (ignore) return;
        setForm(Object.fromEntries(FIELDS.map((f) => [f.key, info[f.key] || ''])));
        setUpdatedAt(info.updated_at);
      })
      .catch(() => !ignore && setError('Could not load the laboratory information.'))
      .finally(() => !ignore && setLoading(false));
    return () => {
      ignore = true;
    };
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const saved = await updateLabInfo(form);
      setForm(Object.fromEntries(FIELDS.map((f) => [f.key, saved[f.key] || ''])));
      setUpdatedAt(saved.updated_at);
      setSuccess('Laboratory information saved.');
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save. Check the fields and try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <Navbar />
      <div className="page-container">
        <div className="form-card">
          <div className="card-header">
            <h1 className="card-title">Laboratory Information</h1>
            <p className="form-subtitle">
              {canEdit
                ? 'Shown to staff and printed on receipts. Only lab managers can change it.'
                : 'Managed by the lab manager.'}
              {updatedAt && ` Last updated ${new Date(updatedAt).toLocaleString()}.`}
            </p>
          </div>

          {error && <div className="alert alert-danger" role="alert">{error}</div>}
          {success && <div className="alert alert-success" role="status">{success}</div>}

          {loading ? (
            <p className="loading-text">Loading...</p>
          ) : canEdit ? (
            <form onSubmit={handleSubmit} className="patient-form" id="lab-info-form">
              <div className="form-grid">
                {FIELDS.map((f) => (
                  <div key={f.key} className={`form-group${f.full ? ' full-width' : ''}`}>
                    <label htmlFor={`lab-${f.key}`} className="form-label">
                      {f.label}{f.required ? ' *' : ''}
                    </label>
                    {f.multiline ? (
                      <textarea
                        id={`lab-${f.key}`}
                        className="form-input"
                        rows={3}
                        maxLength={f.maxLength}
                        value={form[f.key]}
                        onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                      />
                    ) : (
                      <input
                        id={`lab-${f.key}`}
                        type={f.type || 'text'}
                        className="form-input"
                        required={f.required}
                        maxLength={f.maxLength}
                        placeholder={f.placeholder}
                        value={form[f.key]}
                        onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                      />
                    )}
                  </div>
                ))}
              </div>
              <div className="form-actions">
                <button type="submit" className="btn btn-primary" disabled={saving} id="save-lab-info-btn">
                  {saving ? 'Saving...' : 'Save'}
                </button>
              </div>
            </form>
          ) : (
            <dl className="form-grid" id="lab-info-details">
              {FIELDS.map((f) => (
                <div key={f.key} className={`form-group${f.full ? ' full-width' : ''}`}>
                  <dt className="form-label">{f.label}</dt>
                  <dd style={{ margin: 0, whiteSpace: 'pre-line' }}>{form[f.key] || '—'}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>
    </>
  );
}
