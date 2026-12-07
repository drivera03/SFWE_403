import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { changePassword } from "../services/auth";
import { useAuth } from "../hooks/useAuth";
import { homePathForRole } from "../utils/roleHome";

const MIN_LENGTH = 8; // matches ChangePasswordRequest / RegisterRequest (8 characters to 72 bytes)

export default function ChangePassword() {
  const { logout, currentUser, refreshUser } = useAuth();
  const navigate = useNavigate();
  // ConOps 6.2.3: first sign-in with the temporary password from the lab manager.
  const firstLogin = Boolean(currentUser?.must_change_password);
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const update = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSuccess(false);

    if (form.next.length < MIN_LENGTH) {
      setError(`New password must be at least ${MIN_LENGTH} characters.`);
      return;
    }
    if (form.next !== form.confirm) {
      setError("New passwords do not match.");
      return;
    }
    if (form.next === form.current) {
      setError("New password must be different from the current password.");
      return;
    }

    setLoading(true);
    try {
      await changePassword(form.current, form.next);
      setForm({ current: "", next: "", confirm: "" });
      if (firstLogin) {
        const me = await refreshUser();
        navigate(homePathForRole(me?.role), { replace: true });
        return;
      }
      setSuccess(true);
    } catch (err) {
      if (err.status === 401) {
        logout(); // ProtectedRoute sends the user to /login
        return;
      }
      if (err.status === 423 && err.retryAfter) {
        const minutes = Math.ceil(err.retryAfter / 60);
        setError(`Account temporarily locked. Try again in about ${minutes} minute${minutes === 1 ? "" : "s"}.`);
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthLayout
      title={firstLogin ? "Create your password" : "Change password"}
      subtitle={firstLogin
        ? "Your account was set up with a temporary password. Choose your own to finish signing in."
        : "Enter your current password, then choose a new one."}
      footer={firstLogin
        ? <button type="button" className="auth-link-btn" onClick={() => { logout(); navigate("/login"); }}>Sign out</button>
        : <Link to="/">Back to home</Link>}
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        {firstLogin && (
          <div className="auth-success" role="status" id="first-login-notice">
            Welcome! For your security, replace the temporary password your lab manager gave you.
          </div>
        )}
        {error && <div className="auth-error" role="alert">{error}</div>}
        {success && <div className="auth-success" role="status">Password updated successfully.</div>}

        <label htmlFor="current">{firstLogin ? "Temporary password" : "Current password"}</label>
        <input id="current" name="current" type="password" autoComplete="current-password" required
          value={form.current} onChange={update} />

        <label htmlFor="next">New password</label>
        <input id="next" name="next" type="password" autoComplete="new-password" required
          minLength={MIN_LENGTH} value={form.next} onChange={update} />

        <label htmlFor="confirm">Confirm new password</label>
        <input id="confirm" name="confirm" type="password" autoComplete="new-password" required
          value={form.confirm} onChange={update} />

        <button className="auth-btn" type="submit" disabled={loading}>
          {loading ? "Updating..." : "Update password"}
        </button>
      </form>
    </AuthLayout>
  );
}