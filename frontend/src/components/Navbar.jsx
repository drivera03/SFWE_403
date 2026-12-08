import { useState, useEffect, useCallback } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { BeakerIcon } from './Icons';
import { getLowStock, getExpiring } from '../services/inventory';
import { canUploadMachineResults } from '../services/machineResultUploads';
import InventoryNotificationModal from './InventoryNotificationModal';
import { canCheckout } from '../utils/pricing';
import { CriticalAlertsSection } from './CriticalNotifications';
import { useCriticalNotifications } from '../hooks/useCriticalNotifications';
import { getMachineResultFailureCounts, MACHINE_RESULTS_CHANGED_EVENT } from '../services/machineResults';

// Roles that receive critical-result notifications (matches the backend).
const CRITICAL_ALERT_ROLES = ['technician', 'lab_technician'];

// Roles that review analyzer results that could not be applied to a test.
const MACHINE_RESULT_ROLES = ['technician', 'lab_technician', 'lab_manager', 'manager'];
const MACHINE_RESULT_POLL_MS = 60000;

export default function Navbar() {
  const { currentUser, isAuthenticated, switchRole, logout } = useAuth() || {};
  const location = useLocation();
  const navigate = useNavigate();

  const [lowStockItems, setLowStockItems] = useState([]);
  const [expiringItems, setExpiringItems] = useState([]);
  const [isAlertModalOpen, setIsAlertModalOpen] = useState(false);

  const role = currentUser?.role?.toLowerCase() || '';
  const isManager = ['lab_manager', 'manager'].includes(role);
  const isBilling = role === 'billing';
  // ConOps 6.5.4: technicians use the operational report.
  const isTechnician = ['technician', 'lab_technician'].includes(role);
  const isPatient = role === 'patient';
  const isProvider = role === 'physician';
  // External users see only their own view and can't switch roles.
  const isExternal = isPatient || isProvider;
  const isCashier = canCheckout(role);
  const hasInventoryAccess = [
    'lab_manager',
    'manager',
    'technician',
    'lab_technician',
    'specimen_collector',
  ].includes(role);

  useEffect(() => {
    if (!isAuthenticated || !hasInventoryAccess) return;

    let ignore = false;
    Promise.all([
      getLowStock().catch(() => []),
      getExpiring(30).catch(() => []),
    ]).then(([lowData, expData]) => {
      if (ignore) return;
      const low = Array.isArray(lowData) ? lowData : [];
      const exp = Array.isArray(expData) ? expData : [];
      setLowStockItems(low);
      setExpiringItems(exp);

      const totalAlerts = low.length + exp.length;
      if (totalAlerts > 0) {
        const sessionKey = `clms_alert_seen_${currentUser?.id || currentUser?.email || 'user'}_${role}`;
        if (!sessionStorage.getItem(sessionKey)) {
          setIsAlertModalOpen(true);
          sessionStorage.setItem(sessionKey, '1');
        }
      }
    });

    return () => {
      ignore = true;
    };
  }, [isAuthenticated, hasInventoryAccess, currentUser?.id, currentUser?.email, role]);

  // Critical results share the Alerts button and popup with inventory alerts.
  const receivesCriticalAlerts = isAuthenticated && CRITICAL_ALERT_ROLES.includes(role);
  const openAlerts = useCallback(() => setIsAlertModalOpen(true), []);
  const closeAlerts = useCallback(() => setIsAlertModalOpen(false), []);
  const critical = useCriticalNotifications({
    enabled: receivesCriticalAlerts,
    userKey: currentUser?.id || currentUser?.email,
    onNew: openAlerts,
  });

  const handleDismissCritical = async (notification) => {
    const dismissed = await critical.dismiss(notification);
    const remaining = critical.notifications.length - 1 + lowStockItems.length + expiringItems.length;
    if (dismissed && remaining <= 0) closeAlerts();
  };

  const handleViewCritical = (notification) => {
    closeAlerts();
    navigate(`/patients/${notification.patient_id}/tests/${notification.test_id}`);
  };

  // Open unmatched/duplicate machine results, for the navbar badge
  const showMachineResults = isAuthenticated && MACHINE_RESULT_ROLES.includes(role);
  const [openMachineResults, setOpenMachineResults] = useState(0);

  useEffect(() => {
    if (!showMachineResults) return;
    let ignore = false;
    const load = () => {
      getMachineResultFailureCounts()
        .then((counts) => {
          if (!ignore) setOpenMachineResults(counts?.open || 0);
        })
        .catch(() => {});
    };
    load();
    const timer = setInterval(load, MACHINE_RESULT_POLL_MS);
    window.addEventListener(MACHINE_RESULTS_CHANGED_EVENT, load);
    return () => {
      ignore = true;
      clearInterval(timer);
      window.removeEventListener(MACHINE_RESULTS_CHANGED_EVENT, load);
    };
  }, [showMachineResults]);

  const roles = [
    { id: 'lab_manager', label: 'Lab Manager' },
    { id: 'specimen_collector', label: 'Specimen Collector' },
    { id: 'technician', label: 'Technician' },
    { id: 'pathologist', label: 'Pathologist' },
    { id: 'billing', label: 'Billing' },
    { id: 'cashier', label: 'Cashier' },
  ];

  const handleSignOut = () => {
    // Show critical-result alerts again at the next sign-in.
    try {
      Object.keys(sessionStorage)
        .filter((key) => key.startsWith('clms_critical_seen_'))
        .forEach((key) => sessionStorage.removeItem(key));
    } catch {
      // Storage unavailable; nothing to clear.
    }
    logout?.();
    navigate('/login');
  };

  const inventoryAlerts = lowStockItems.length + expiringItems.length;
  const criticalAlerts = critical.notifications.length;
  const totalAlerts = inventoryAlerts + criticalAlerts;
  const alertsTitle =
    totalAlerts === 0
      ? 'No alerts'
      : [
          criticalAlerts > 0 && `${criticalAlerts} critical result${criticalAlerts !== 1 ? 's' : ''}`,
          inventoryAlerts > 0 && `${inventoryAlerts} inventory item${inventoryAlerts !== 1 ? 's' : ''}`,
        ]
          .filter(Boolean)
          .join(', ') + (totalAlerts === 1 ? ' needs attention' : ' need attention');

  const isPatientsActive =
    location.pathname.startsWith('/patients') &&
    !location.pathname.includes('intake') &&
    !location.pathname.endsWith('/new');

  // "/new" covers /tests/new and /patients/:id/tests/new, but not /accounts/new.
  const isIntakeActive =
    location.pathname.includes('intake') ||
    location.pathname.startsWith('/tests') ||
    (location.pathname.endsWith('/new') && !location.pathname.startsWith('/accounts'));

  const isInventoryActive = location.pathname.startsWith('/inventory');
  const isMaintenanceActive = location.pathname.includes('maintenance');
  const isMachineResultsActive = location.pathname === '/unmatched-results';
  const isUnlockActive = location.pathname === '/unlock-accounts';
  const isLabInfoActive = location.pathname === '/lab-info';
  const isCreateAccountActive = location.pathname === '/accounts/new';
  const isReportsActive = location.pathname.startsWith('/reports') || location.pathname === '/audit-trail';
  const isCheckoutActive = location.pathname.startsWith('/checkout') || location.pathname.startsWith('/purchases');

  return (
    <>
      <nav className="nav" style={{ position: 'sticky', top: 0, zIndex: 100, width: '100%', background: 'var(--navy)' }}>
        <div
          className="container nav-inner"
          style={{
            maxWidth: '1440px',
            width: '100%',
            padding: '0 16px',
            minHeight: '64px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '12px',
            flexWrap: 'nowrap',
          }}
        >
          {/* Left: Brand Logo & Main Nav Links */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '16px',
              minWidth: 0,
              flex: '1 1 auto',
              overflowX: 'auto',
              scrollbarWidth: 'none',
              msOverflowStyle: 'none',
            }}
          >
            <Link to="/" className="logo" style={{ textDecoration: 'none', flexShrink: 0 }}>
              <span className="logo-icon">
                <BeakerIcon size={20} />
              </span>
              <span className="logo-text" style={{ fontSize: '1.25rem' }}>CLMS</span>
            </Link>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                flexShrink: 0,
                whiteSpace: 'nowrap',
              }}
            >
              {!isAuthenticated ? (
                <>
                  <Link to="/#features" className="nav-link" style={{ padding: '5px 8px', fontSize: '0.85rem' }}>Features</Link>
                  <Link to="/#how" className="nav-link" style={{ padding: '5px 8px', fontSize: '0.85rem' }}>How it works</Link>
                  <Link to="/#roles" className="nav-link" style={{ padding: '5px 8px', fontSize: '0.85rem' }}>Roles</Link>
                </>
              ) : isPatient ? (
                <Link
                  to="/portal"
                  className="nav-link"
                  style={{
                    padding: '5px 8px',
                    fontSize: '0.84rem',
                    ...(location.pathname.startsWith('/portal')
                      ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                      : {}),
                  }}
                  id="nav-portal-link"
                >
                  My Results
                </Link>
              ) : isProvider ? (
                <Link
                  to="/provider"
                  className="nav-link"
                  style={{
                    padding: '5px 8px',
                    fontSize: '0.84rem',
                    ...(location.pathname.startsWith('/provider')
                      ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                      : {}),
                  }}
                  id="nav-provider-link"
                >
                  Ordered Tests
                </Link>
              ) : (
                <>
                  <Link
                    to="/patients"
                    className="nav-link"
                    style={{
                      padding: '5px 8px',
                      fontSize: '0.84rem',
                      ...(isPatientsActive
                        ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                        : {}),
                    }}
                  >
                    Patients
                  </Link>

                  <Link
                    to="/tests/intake"
                    className="nav-link"
                    style={{
                      padding: '5px 8px',
                      fontSize: '0.84rem',
                      ...(isIntakeActive
                        ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                        : {}),
                    }}
                    id="nav-test-intake-link"
                  >
                    Test Intake
                  </Link>

                  {showMachineResults && (
                    <Link
                      to="/unmatched-results"
                      className="nav-link"
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(isMachineResultsActive
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                      id="nav-unmatched-results-link"
                      aria-label={
                        openMachineResults > 0
                          ? `Unmatched Results, ${openMachineResults} open`
                          : 'Unmatched Results'
                      }
                    >
                      Unmatched Results
                      {openMachineResults > 0 && (
                        <span
                          aria-hidden="true"
                          style={{
                            marginLeft: '6px',
                            background: '#b45309',
                            color: '#ffffff',
                            padding: '1px 6px',
                            borderRadius: '10px',
                            fontSize: '0.7rem',
                            fontWeight: 700,
                          }}
                        >
                          {openMachineResults > 99 ? '99+' : openMachineResults}
                        </span>
                      )}
                    </Link>
                  )}

                  <Link
                    to="/inventory"
                    className="nav-link"
                    style={{
                      padding: '5px 8px',
                      fontSize: '0.84rem',
                      ...(isInventoryActive
                        ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                        : {}),
                    }}
                    id="nav-inventory-link"
                  >
                    Inventory
                    {inventoryAlerts > 0 && (
                      <span
                        style={{
                          marginLeft: '5px',
                          background: '#ab0520',
                          color: '#ffffff',
                          padding: '1px 5px',
                          borderRadius: '10px',
                          fontSize: '0.68rem',
                          fontWeight: 700,
                        }}
                      >
                        {inventoryAlerts}
                      </span>
                    )}
                  </Link>

                  <Link
                    to="/equipment/maintenance"
                    className="nav-link"
                    style={{
                      padding: '5px 8px',
                      fontSize: '0.84rem',
                      ...(isMaintenanceActive
                        ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                        : {}),
                    }}
                    id="nav-equipment-maintenance-link"
                    title="Equipment Maintenance"
                  >
                    Maintenance
                  </Link>

                  {isCashier && (
                    <Link
                      to="/checkout"
                      className="nav-link"
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(isCheckoutActive
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                      id="nav-checkout-link"
                      title="Point of Sale Checkout"
                    >
                      Checkout
                    </Link>
                  )}

                  {canUploadMachineResults(role) && (
                    <Link to="/machine-results" className="nav-link"
                      aria-current={location.pathname === '/machine-results' ? 'page' : undefined}
                      style={{ padding: '5px 8px', fontSize: '0.84rem', ...(location.pathname === '/machine-results' ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' } : {}) }}>
                      Machine Results
                    </Link>
                  )}

                  {isManager && (
                    <Link
                      to="/unlock-accounts"
                      className="nav-link"
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(isUnlockActive
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                      title="Unlock Accounts"
                    >
                      Unlock Users
                    </Link>
                  )}

                  {isManager && (
                    <Link
                      to="/accounts/new"
                      className="nav-link"
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(isCreateAccountActive
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                      title="Create a user account (staff, patient or provider)"
                    >
                      Create Account
                    </Link>
                  )}

                  {isManager && (
                    <Link
                      to="/lab-info"
                      className="nav-link"
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(isLabInfoActive
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                      title="Laboratory information (name, address, phone, hours)"
                    >
                      Lab Info
                    </Link>
                  )}

                  {(isManager || isBilling || isTechnician) && (
                    <Link
                      to={isManager ? '/reports' : isBilling ? '/reports/financial' : '/reports/operational'}
                      className="nav-link"
                      aria-current={isReportsActive ? 'page' : undefined}
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(isReportsActive
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                    >
                      Reports
                    </Link>
                  )}

                  {isManager && (
                    <Link
                      to="/activity-logs"
                      className="nav-link"
                      style={{
                        padding: '5px 8px',
                        fontSize: '0.84rem',
                        ...(location.pathname === '/activity-logs'
                          ? { color: '#ffffff', fontWeight: 700, borderBottom: '2px solid #ab0520' }
                          : {}),
                      }}
                      title="Activity Logs"
                    >
                      Activity Logs
                    </Link>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Right: Actions, Alerts, Persona Switcher & User Profile (ALWAYS VISIBLE) */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              flexShrink: 0,
              marginLeft: 'auto',
            }}
          >
            {isAuthenticated && (hasInventoryAccess || receivesCriticalAlerts) && (
              <button
                type="button"
                onClick={() => {
                  critical.refresh();
                  openAlerts();
                }}
                title={alertsTitle}
                aria-label={totalAlerts > 0 ? `Alerts: ${alertsTitle}` : 'Alerts: none'}
                id="nav-alerts-btn"
                style={{
                  background: totalAlerts > 0 ? 'rgba(239, 68, 68, 0.25)' : 'rgba(255, 255, 255, 0.1)',
                  border: totalAlerts > 0 ? '1px solid #ef4444' : '1px solid rgba(255, 255, 255, 0.25)',
                  borderRadius: '16px',
                  padding: '4px 9px',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px',
                  cursor: 'pointer',
                  color: '#ffffff',
                  fontSize: '0.78rem',
                  fontWeight: 600,
                  transition: 'all 0.15s ease',
                  flexShrink: 0,
                }}
              >
                <span style={{ fontSize: '0.9rem' }} aria-hidden="true">🔔</span>
                <span className="alerts-btn-label">Alerts</span>
                {totalAlerts > 0 && (
                  <span
                    aria-hidden="true"
                    id="nav-alerts-count"
                    style={{
                      background: '#ef4444',
                      color: '#ffffff',
                      borderRadius: '50%',
                      padding: '1px 5px',
                      fontSize: '0.7rem',
                      fontWeight: 700,
                      lineHeight: 1.1,
                    }}
                  >
                    {totalAlerts}
                  </span>
                )}
              </button>
            )}

            {/* Role switcher: a testing aid for lab manager accounts only (the backend refuses everyone else) */}
            {isAuthenticated && !isExternal && ['lab_manager', 'manager'].includes(currentUser?.account_role) && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexShrink: 0 }}>
                <span
                  style={{
                    fontSize: '0.7rem',
                    color: 'rgba(255,255,255,0.7)',
                    textTransform: 'uppercase',
                    letterSpacing: '0.4px',
                  }}
                >
                  Role:
                </span>
                <select
                  value={currentUser?.role || ''}
                  onChange={(e) => switchRole?.(e.target.value)}
                  style={{
                    background: 'rgba(255,255,255,0.18)',
                    color: '#ffffff',
                    border: '1px solid rgba(255,255,255,0.3)',
                    borderRadius: '4px',
                    padding: '3px 6px',
                    fontSize: '0.75rem',
                    outline: 'none',
                    cursor: 'pointer',
                    maxWidth: '120px',
                  }}
                  title="Switch active role persona"
                >
                  {roles.map((r) => (
                    <option key={r.id} value={r.id} style={{ color: '#0f172a' }}>
                      {r.label}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* User Info & Logout */}
            {isAuthenticated && currentUser ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexShrink: 0 }}>
                <div
                  title={currentUser.email || currentUser.username}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px',
                    background: 'rgba(255,255,255,0.12)',
                    padding: '3px 8px',
                    borderRadius: '6px',
                    border: '1px solid rgba(255,255,255,0.2)',
                    maxWidth: '180px',
                  }}
                >
                  <span
                    style={{
                      fontSize: '0.78rem',
                      color: 'rgba(255,255,255,0.95)',
                      fontWeight: 500,
                      maxWidth: '110px',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      display: 'inline-block',
                    }}
                  >
                    {currentUser.email || currentUser.username}
                  </span>
                  <span
                    className="role-tag"
                    style={{
                      background: 'rgba(255,255,255,0.25)',
                      padding: '1px 5px',
                      borderRadius: '4px',
                      fontSize: '0.66rem',
                      textTransform: 'capitalize',
                      color: '#ffffff',
                      fontWeight: 600,
                      flexShrink: 0,
                    }}
                  >
                    {currentUser.role}
                  </span>
                </div>

                <button
                  type="button"
                  className="btn btn-red"
                  style={{
                    border: 'none',
                    cursor: 'pointer',
                    fontSize: '0.78rem',
                    padding: '5px 12px',
                    flexShrink: 0,
                    whiteSpace: 'nowrap',
                  }}
                  onClick={handleSignOut}
                  id="nav-signout-btn"
                >
                  Sign out
                </button>
              </div>
            ) : (
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <Link
                  to="/login"
                  className="btn btn-red"
                  style={{
                    border: 'none',
                    cursor: 'pointer',
                    fontSize: '0.82rem',
                    padding: '6px 14px',
                    textDecoration: 'none',
                  }}
                >
                  Sign in
                </Link>
              </div>
            )}
          </div>
        </div>
      </nav>

      {/* Low Stock & Expiring Notification Popup */}
      <InventoryNotificationModal
        isOpen={isAlertModalOpen}
        onClose={closeAlerts}
        lowStockItems={lowStockItems}
        expiringItems={expiringItems}
        criticalCount={criticalAlerts}
        criticalSection={
          <CriticalAlertsSection
            notifications={critical.notifications}
            busyId={critical.busyId}
            error={critical.error}
            onDismiss={handleDismissCritical}
            onView={handleViewCritical}
          />
        }
      />
    </>
  );
}
