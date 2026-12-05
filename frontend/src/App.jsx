import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import Navbar from './components/Navbar';
import Home from './pages/Home';
import Login from './pages/Login';
import Signup from './pages/Signup';
import ChangePassword from './pages/ChangePassword';
import ProtectedRoute from './components/ProtectedRoute';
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
import PatientPortal from './pages/PatientPortal';
import ProviderPortal from './pages/ProviderPortal';
import { PATIENT_PORTAL_PATH, PATIENT_ROLE, PHYSICIAN_ROLE, PROVIDER_PORTAL_PATH } from './utils/roles';
import './index.css';

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <div className="patient-page">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/login" element={<Login />} />
            <Route path="/signup" element={<Signup />} />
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
            </Route>
            <Route element={<ProtectedRoute roles={[PATIENT_ROLE]} />}>
              <Route path={PATIENT_PORTAL_PATH} element={<PatientPortal />} />
            </Route>
            <Route element={<ProtectedRoute roles={[PHYSICIAN_ROLE]} />}>
              <Route path={PROVIDER_PORTAL_PATH} element={<ProviderPortal />} />
            </Route>
            {/* Lab staff only; patient and provider accounts are sent to their portal. */}
            <Route element={<ProtectedRoute staffOnly />}>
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
              <Route path="/equipment/maintenance" element={<EquipmentMaintenance />} />
              <Route path="/equipment-maintenance" element={<EquipmentMaintenance />} />
              <Route path="/maintenance" element={<EquipmentMaintenance />} />
              <Route path="/machine-results" element={<MachineResults />} />
              <Route path="/inventory" element={<Inventory />} />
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
