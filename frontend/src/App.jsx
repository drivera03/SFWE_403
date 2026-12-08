import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import Navbar from './components/Navbar';
import Home from './pages/Home';
import Login from './pages/Login';
import ChangePassword from './pages/ChangePassword';
import ProtectedRoute from './components/ProtectedRoute';
import RoleRoute from './components/RoleRoute';
import PatientPortal from './pages/PatientPortal';
import PatientPortalResult from './pages/PatientPortalResult';
import ProviderDashboard from './pages/ProviderDashboard';
import ProviderTestDetail from './pages/ProviderTestDetail';
import Patients from './pages/Patients';
import PatientDetail from './pages/PatientDetail';
import PatientEdit from './pages/PatientEdit';
import PatientTests from './pages/PatientTests';
import TestDetail from './pages/TestDetail';
import TestIntake from './pages/TestIntake';
import UnlockUser from './pages/UnlockUser';
import EquipmentMaintenance from './pages/EquipmentMaintenance';
import Inventory from './pages/Inventory';
import ActivityLogs from './pages/ActivityLogs';
import PurchaseReceipt from './pages/PurchaseReceipt';
import Checkout from './pages/Checkout';
import UnmatchedResults from './pages/UnmatchedResults';
import MachineResults from './pages/MachineResults';
import NotFound from './pages/NotFound';
import LabInfo from './pages/LabInfo';
import CreateAccount from './pages/CreateAccount';
import Reports from './pages/Reports';
import './index.css';

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <div className="patient-page">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/login" element={<Login />} />
            {/* Accounts are created by the lab manager (ConOps 6.2.1); there is no self-signup. */}
            <Route path="/signup" element={<Navigate to="/login" replace />} />
            <Route element={<ProtectedRoute />}>
              <Route
                path="/change-password"
                element={
                  <>
                    <Navbar />
                    <ChangePassword />
                  </>
                }
              />
              {/* Patient results portal: patients only */}
              <Route element={<RoleRoute allow={['patient']} />}>
                <Route
                  path="/portal"
                  element={
                    <>
                      <Navbar />
                      <PatientPortal />
                    </>
                  }
                />
                <Route
                  path="/portal/results/:testId"
                  element={
                    <>
                      <Navbar />
                      <PatientPortalResult />
                    </>
                  }
                />
              </Route>
              {/* Provider test view: ordering physicians only */}
              <Route element={<RoleRoute allow={['physician']} />}>
                <Route
                  path="/provider"
                  element={
                    <>
                      <Navbar />
                      <ProviderDashboard />
                    </>
                  }
                />
                <Route
                  path="/provider/tests/:testId"
                  element={
                    <>
                      <Navbar />
                      <ProviderTestDetail />
                    </>
                  }
                />
              </Route>
              {/* Laboratory staff pages: patients go to /portal, physicians to /provider */}
              <Route element={<RoleRoute deny={['patient', 'physician']} />}>
              <Route path="/patients" element={<Patients />} />
              <Route
                path="/patients/:id"
                element={
                  <>
                    <Navbar />
                    <PatientDetail />
                  </>
                }
              />
              <Route
                path="/patients/:id/edit"
                element={
                  <>
                    <Navbar />
                    <PatientEdit />
                  </>
                }
              />
              <Route
                path="/patients/:id/tests"
                element={
                  <>
                    <Navbar />
                    <PatientTests />
                  </>
                }
              />
              <Route
                path="/patients/:id/tests/:testId"
                element={
                  <>
                    <Navbar />
                    <TestDetail />
                  </>
                }
              />
              <Route path="/patients/:id/tests/new" element={<TestIntake />} />
              <Route path="/patients/:id/intake" element={<TestIntake />} />
              <Route path="/tests/intake" element={<TestIntake />} />
              <Route path="/test/intake" element={<TestIntake />} />
              <Route path="/tests/new" element={<TestIntake />} />
              <Route
                path="/unlock-accounts"
                element={
                  <>
                    <Navbar />
                    <UnlockUser />
                  </>
                }
              />
              <Route
                path="/accounts/new"
                element={
                  <>
                    <Navbar />
                    <CreateAccount />
                  </>
                }
              />
              <Route path="/equipment/maintenance" element={<EquipmentMaintenance />} />
              <Route path="/equipment-maintenance" element={<EquipmentMaintenance />} />
              <Route path="/maintenance" element={<EquipmentMaintenance />} />
              <Route path="/machine-results" element={<MachineResults />} />
              <Route path="/inventory" element={<Inventory />} />
              <Route path="/lab-info" element={<LabInfo />} />
              <Route path="/reports" element={<><Navbar /><Reports /></>} />
              <Route path="/reports/financial" element={<><Navbar /><Reports initialTab="financial" /></>} />
              <Route path="/reports/inventory" element={<><Navbar /><Reports initialTab="inventory" /></>} />
              <Route path="/reports/operational" element={<><Navbar /><Reports initialTab="operational" /></>} />
              <Route path="/reports/compliance" element={<><Navbar /><Reports initialTab="compliance" /></>} />
              <Route path="/reports/audit-trail" element={<><Navbar /><Reports initialTab="audit" /></>} />
              <Route path="/audit-trail" element={<><Navbar /><Reports initialTab="audit" /></>} />
              <Route
                path="/activity-logs"
                element={
                  <>
                    <Navbar />
                    <ActivityLogs />
                  </>
                }
              />
              <Route
                path="/checkout"
                element={
                  <>
                    <Navbar />
                    <Checkout />
                  </>
                }
              />
              <Route
                path="/purchases/:id/receipt"
                element={
                  <>
                    <Navbar />
                    <PurchaseReceipt />
                  </>
                }
              />
              <Route
                path="/unmatched-results"
                element={
                  <>
                    <Navbar />
                    <UnmatchedResults />
                  </>
                }
              />
              </Route>
            </Route>
            <Route
              path="*"
              element={
                <>
                  <Navbar />
                  <NotFound />
                </>
              }
            />
          </Routes>
        </div>
      </BrowserRouter>
    </AuthProvider>
  );
}
