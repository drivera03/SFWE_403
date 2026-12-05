import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { homePathForRole } from '../utils/roleHome';

// Gates a group of routes by role. Use inside <ProtectedRoute>.
//   <RoleRoute allow={['patient']} />  only these roles
//   <RoleRoute deny={['patient']} />   everyone except these roles
// Users who can't enter are sent to their own home page.
export default function RoleRoute({ allow, deny }) {
  const { currentUser } = useAuth();
  const role = (currentUser?.role || '').toLowerCase();

  const allowed = (!allow || allow.includes(role)) && (!deny || !deny.includes(role));
  if (allowed) return <Outlet />;

  return <Navigate to={homePathForRole(role)} replace />;
}
