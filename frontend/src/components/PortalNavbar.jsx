import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { BeakerIcon } from './Icons';
import { homePathFor, PATIENT_ROLE } from '../utils/roles';

// Navbar for patient and provider accounts: no lab links and no role switcher.
export default function PortalNavbar() {
  const { currentUser, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const role = (currentUser?.role || '').toLowerCase();
  const home = homePathFor(role);
  const homeLabel = role === PATIENT_ROLE ? 'My Records' : 'My Patients';

  const linkStyle = (active) => ({
    padding: '5px 8px',
    fontSize: '0.84rem',
    ...(active ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' } : {}),
  });

  const handleSignOut = () => {
    logout?.();
    navigate('/login');
  };

  return (
    <nav className="nav" style={{ position: 'sticky', top: 0, zIndex: 100, width: '100%', background: 'var(--navy)' }}>
      <div
        className="container nav-inner"
        style={{ maxWidth: '1440px', width: '100%', padding: '0 16px', minHeight: '64px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <Link to={home} className="logo" style={{ textDecoration: 'none' }}>
            <span className="logo-icon"><BeakerIcon size={20} /></span>
            <span className="logo-text" style={{ fontSize: '1.25rem' }}>CLMS</span>
          </Link>
          <Link to={home} className="nav-link" style={linkStyle(location.pathname === home)}>{homeLabel}</Link>
          <Link to="/change-password" className="nav-link" style={linkStyle(location.pathname === '/change-password')}>
            Change password
          </Link>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span style={{ fontSize: '0.78rem', color: 'rgba(255,255,255,0.95)' }}>
            {currentUser?.email || currentUser?.username}
          </span>
          <span
            className="role-tag"
            style={{ background: 'rgba(255,255,255,0.25)', padding: '1px 5px', borderRadius: '4px', fontSize: '0.66rem', textTransform: 'capitalize', color: '#ffffff', fontWeight: 600 }}
          >
            {currentUser?.role}
          </span>
          <button
            type="button"
            className="btn btn-red"
            style={{ border: 'none', cursor: 'pointer', fontSize: '0.78rem', padding: '5px 12px' }}
            onClick={handleSignOut}
            id="portal-signout-btn"
          >
            Sign out
          </button>
        </div>
      </div>
    </nav>
  );
}
