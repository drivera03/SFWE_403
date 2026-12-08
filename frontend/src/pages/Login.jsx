import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { useAuth } from "../hooks/useAuth";
import { homePathForRole } from "../utils/roleHome";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const update = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const me = await login(form.email, form.password);
      const from = location.state?.from;
      const destination = from?.pathname?.startsWith("/") &&
        !from.pathname.startsWith("//") && from.pathname !== "/login"
        ? { pathname: from.pathname, search: from.search, hash: from.hash }
        : homePathForRole(me?.role);
      // ConOps 6.2.3: replace the lab manager's temporary password first.
      navigate(me?.must_change_password ? "/change-password" : destination, { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthLayout
      title="Sign in"
      subtitle="Sign in with your CLMS account."
      footer={
        <>
          Need an account? Ask your lab manager.
          <br />
          <Link to="/change-password">Change password</Link>
        </>
      }
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        {location.state?.accountCreated && <div className="auth-success" role="status">Account created. Sign in with your email and password.</div>}
        {error && <div className="auth-error" role="alert">{error}</div>}

        <label htmlFor="email">Email address</label>
        <input id="email" name="email" type="email" autoComplete="email" required
          value={form.email} onChange={update} placeholder="name@example.com" />

        <label htmlFor="password">Password</label>
        <input id="password" name="password" type="password" autoComplete="current-password" required
          value={form.password} onChange={update} />

        <button className="auth-btn" type="submit" disabled={loading}>
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </AuthLayout>
  );
}
