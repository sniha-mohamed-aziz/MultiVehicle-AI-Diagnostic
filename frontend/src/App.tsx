import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/components/layout/AppShell'
import { AuthProvider } from '@/components/auth/AuthProvider'
import { FullScreenLoader } from '@/components/auth/AuthShell'
import { PublicOnly, RequireAdmin, RequireAuth } from '@/components/auth/guards'

// Route-level code splitting keeps the first paint light; the 3D chunk loads on demand inside the viewer.
const Dashboard = lazy(() => import('@/pages/Dashboard'))
const VehicleSelect = lazy(() => import('@/pages/VehicleSelect'))
const Register = lazy(() => import('@/pages/Register'))
const Diagnostic = lazy(() => import('@/pages/Diagnostic'))
const Results = lazy(() => import('@/pages/Results'))
const History = lazy(() => import('@/pages/History'))
const Reports = lazy(() => import('@/pages/Reports'))
const Settings = lazy(() => import('@/pages/Settings'))
const Verify = lazy(() => import('@/pages/Verify'))
const Login = lazy(() => import('@/pages/Login'))
const SignUp = lazy(() => import('@/pages/SignUp'))
const ForgotPassword = lazy(() => import('@/pages/ForgotPassword'))
const Profile = lazy(() => import('@/pages/Profile'))
const Users = lazy(() => import('@/pages/Users'))
const DrivingSimulatorPage = lazy(() => import('@/components/driving-simulator/DrivingSimulator'))

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Suspense fallback={<FullScreenLoader />}>
          <Routes>
            {/* Public: report verification (QR) never needs an account and never shows personal data */}
            <Route path="/verify/:code" element={<Verify />} />
            <Route element={<PublicOnly />}>
              <Route path="/login" element={<Login />} />
              <Route path="/signup" element={<SignUp />} />
              <Route path="/forgot-password" element={<ForgotPassword />} />
            </Route>
            <Route element={<RequireAuth />}>
              <Route element={<AppShell />}>
                <Route index element={<Dashboard />} />
                <Route path="vehicles" element={<VehicleSelect />} />
                <Route path="vehicles/register" element={<Register />} />
                <Route path="diagnostic" element={<Diagnostic />} />
                <Route path="simulator/3d" element={<DrivingSimulatorPage />} />
                <Route path="results/:id" element={<Results />} />
                <Route path="history" element={<History />} />
                <Route path="reports" element={<Reports />} />
                <Route path="settings" element={<Settings />} />
                <Route path="profile" element={<Profile />} />
                <Route element={<RequireAdmin />}><Route path="admin/users" element={<Users />} /></Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Route>
          </Routes>
        </Suspense>
      </AuthProvider>
    </BrowserRouter>
  )
}
