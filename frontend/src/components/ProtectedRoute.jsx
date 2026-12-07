import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

const CHANGE_PASSWORD_PATH = "/change-password";

export default function ProtectedRoute() {
  const { isAuthenticated, loading, currentUser } = useAuth();
  const location = useLocation();

  if (loading) return null; // shows nothing while the saved token is being checked
  if (!isAuthenticated) return <Navigate to="/login" state={{ from: location }} replace />;
  // ConOps 6.2.3: a user with the lab manager's temporary password must choose
  // their own before using anything else (the backend enforces the same rule).
  if (currentUser?.must_change_password && location.pathname !== CHANGE_PASSWORD_PATH) {
    return <Navigate to={CHANGE_PASSWORD_PATH} replace />;
  }
  return <Outlet />;
}
