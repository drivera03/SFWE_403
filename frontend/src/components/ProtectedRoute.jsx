import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { homePathFor, isExternalRole } from "../utils/roles";

/**
 * Requires a signed-in user.
 *  - roles: only these roles may open the nested routes.
 *  - staffOnly: patient and provider accounts may not open the nested routes.
 * A signed-in user who may not open a page is sent to their own home page.
 * The backend enforces the same rules; this only keeps people off pages that
 * would just show "forbidden".
 */
export default function ProtectedRoute({ roles, staffOnly = false }) {
  const { isAuthenticated, loading, currentUser } = useAuth();
  const location = useLocation();

  if (loading) return null; // shows nothing while the saved token is being checked
  if (!isAuthenticated) return <Navigate to="/login" state={{ from: location }} replace />;

  const role = (currentUser?.role || "").toLowerCase();
  const allowed = roles ? roles.includes(role) : !(staffOnly && isExternalRole(role));
  if (!allowed) return <Navigate to={homePathFor(role)} replace />;

  return <Outlet />;
}
