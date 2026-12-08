import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { useAuth } from "../hooks/useAuth";
import { getPatients, registerUser } from "../services/api";
import { getPhysicians } from "../services/tests";

// ConOps 6.2.1 / MVP 1-c: only the lab manager creates accounts. The password
// set here is temporary: the user must replace it at first sign-in (6.2.3).
// Patient and provider accounts are linked to their record, which decides what
// they can see.
const ROLES = [
  { value: "technician", label: "Lab technician" },
  { value: "specimen_collector", label: "Specimen collector" },
  { value: "pathologist", label: "Pathologist" },
  { value: "cashier", label: "Cashier" },
  { value: "billing", label: "Billing" },
  { value: "lab_manager", label: "Lab manager" },
  { value: "patient", label: "Patient (sees only their own results)" },
  { value: "physician", label: "Healthcare provider (sees only their patients)" },
];
const EMPTY = { email: "", password: "", role: "technician", patient_id: "", physician_id: "" };
const MIN_LENGTH = 8;

const patientLabel = (p) =>
  `${p.name || [p.first_name, p.last_name].filter(Boolean).join(" ") || "Patient"} (#${p.id}${p.dob ? `, DOB ${p.dob}` : ""})`;

function errorMessage(err) {
  const detail = err.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg.replace(/^Value error, /, "")).join(" ");
  return "Could not create the account.";
}

export default function CreateAccount() {
  const { currentUser } = useAuth();
  const isManager = ["lab_manager", "manager"].includes((currentUser?.role || "").toLowerCase());
  const [form, setForm] = useState(EMPTY);
  const [patients, setPatients] = useState([]);
  const [physicians, setPhysicians] = useState([]);
  const [error, setError] = useState("");
  const [created, setCreated] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isManager) return undefined;
    let ignore = false;
    Promise.all([getPatients().catch(() => []), getPhysicians().catch(() => [])]).then(([pts, docs]) => {
      if (ignore) return;
      setPatients(Array.isArray(pts) ? pts : []);
      setPhysicians(Array.isArray(docs) ? docs : []);
    });
    return () => {
      ignore = true;
    };
  }, [isManager]);

  const update = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setCreated(null);
    if (form.password.length < MIN_LENGTH) {
      setError(`The temporary password must be at least ${MIN_LENGTH} characters.`);
      return;
    }
    const body = { email: form.email.trim(), password: form.password, role: form.role };
    if (form.role === "patient") body.patient_id = Number(form.patient_id);
    if (form.role === "physician") body.physician_id = Number(form.physician_id);
    setSubmitting(true);
    try {
      const user = await registerUser(body);
      setCreated({ email: user.email, role: ROLES.find((r) => r.value === user.role)?.label || user.role });
      setForm(EMPTY);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  if (!isManager) {
    return (
      <AuthLayout title="Create account" footer={<Link to="/patients">Back to patients</Link>}>
        <div className="auth-error" role="alert">Only the lab manager can create accounts.</div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Create account"
      subtitle="Give the new user a temporary password. They choose their own at first sign-in."
      footer={<Link to="/patients">Back to patients</Link>}
    >
      <form className="auth-form" onSubmit={handleSubmit} id="create-account-form">
        {error && <div className="auth-error" role="alert">{error}</div>}
        {created && (
          <div className="auth-success" role="status" id="account-created">
            Created {created.role} account <strong>{created.email}</strong>. Share the temporary password with
            them; they will be asked to replace it when they first sign in.
          </div>
        )}

        <label htmlFor="new-email">Email address</label>
        <input id="new-email" name="email" type="email" required autoComplete="off"
          value={form.email} onChange={update} placeholder="name@example.com" />

        <label htmlFor="new-password">Temporary password</label>
        <input id="new-password" name="password" type="text" required minLength={MIN_LENGTH} autoComplete="off"
          value={form.password} onChange={update} />

        <label htmlFor="new-role">Role</label>
        <select id="new-role" name="role" value={form.role} onChange={update}>
          {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
        </select>

        {form.role === "patient" && (
          <>
            <label htmlFor="new-patient">Patient record</label>
            <select id="new-patient" name="patient_id" required value={form.patient_id} onChange={update}>
              <option value="">Select the patient</option>
              {patients.map((p) => <option key={p.id} value={p.id}>{patientLabel(p)}</option>)}
            </select>
          </>
        )}
        {form.role === "physician" && (
          <>
            <label htmlFor="new-physician">Physician record</label>
            <select id="new-physician" name="physician_id" required value={form.physician_id} onChange={update}>
              <option value="">Select the physician</option>
              {physicians.map((d) => <option key={d.id} value={d.id}>{d.name} (#{d.id})</option>)}
            </select>
          </>
        )}

        <button className="auth-btn" type="submit" disabled={submitting} id="create-account-btn">
          {submitting ? "Creating..." : "Create account"}
        </button>
      </form>
    </AuthLayout>
  );
}
