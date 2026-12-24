import { Suspense, lazy } from 'react'
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { Toaster } from '@/components/ui/toaster'
import { useAuth } from '@/hooks/useAuth'

// Layouts
import { MainLayout } from '@/components/layout/MainLayout'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { PricingLayout } from '@/components/layout/PricingLayout'

// Pages
import { LandingPage } from '@/pages/LandingPage'
import { LoginPage } from '@/pages/auth/LoginPage'
import { RegisterPage } from '@/pages/auth/RegisterPage'

import { AdminRoute } from '@/components/auth/AdminRoute'
import { AdminLayout } from '@/components/layout/AdminLayout'

// Loaded on demand, so a first visit does not download the whole app.
const ForgotPasswordPage = lazy(() => import('@/pages/ForgotPasswordPage').then((m) => ({ default: m.ForgotPasswordPage })))
const ResetPasswordPage = lazy(() => import('@/pages/ResetPasswordPage').then((m) => ({ default: m.ResetPasswordPage })))
const DashboardPage = lazy(() => import('@/pages/dashboard/DashboardPage').then((m) => ({ default: m.DashboardPage })))
const IndicesPage = lazy(() => import('@/pages/indices/IndicesPage').then((m) => ({ default: m.IndicesPage })))
const IndexBuilderPage = lazy(() => import('@/pages/indices/IndexBuilderPage').then((m) => ({ default: m.IndexBuilderPage })))
const IndexDetailPage = lazy(() => import('@/pages/indices/IndexDetailPage').then((m) => ({ default: m.IndexDetailPage })))
const RebalancingPage = lazy(() => import('@/pages/indices/RebalancingPage').then((m) => ({ default: m.RebalancingPage })))
const AnalyticsPage = lazy(() => import('@/pages/indices/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })))
const BacktestsPage = lazy(() => import('@/pages/backtests/BacktestsPage').then((m) => ({ default: m.BacktestsPage })))
const BacktestDetailPage = lazy(() => import('@/pages/backtests/BacktestDetailPage').then((m) => ({ default: m.BacktestDetailPage })))
const ReportsPage = lazy(() => import('@/pages/ReportsPage').then((m) => ({ default: m.ReportsPage })))
const SettingsPage = lazy(() => import('@/pages/settings/SettingsPage').then((m) => ({ default: m.SettingsPage })))
const PricingPage = lazy(() => import('@/pages/settings/PricingPage').then((m) => ({ default: m.PricingPage })))
const PaymentSuccessPage = lazy(() => import('@/pages/settings/PaymentSuccessPage').then((m) => ({ default: m.PaymentSuccessPage })))
const PaymentCancelPage = lazy(() => import('@/pages/settings/PaymentCancelPage').then((m) => ({ default: m.PaymentCancelPage })))
const DataSourcesPage = lazy(() => import('@/pages/data-sources/DataSourcesPage').then((m) => ({ default: m.DataSourcesPage })))
const DeliveryPage = lazy(() => import('@/pages/settings/DeliveryPage').then((m) => ({ default: m.DeliveryPage })))
const EmbedsPage = lazy(() => import('@/pages/settings/EmbedsPage').then((m) => ({ default: m.EmbedsPage })))
const TeamsPage = lazy(() => import('@/pages/teams/TeamsPage').then((m) => ({ default: m.TeamsPage })))
const ContactPage = lazy(() => import('@/pages/ContactPage').then((m) => ({ default: m.ContactPage })))
const PublicIndexPage = lazy(() => import('@/pages/PublicIndexPage').then((m) => ({ default: m.PublicIndexPage })))
const NotFoundPage = lazy(() => import('@/pages/NotFoundPage').then((m) => ({ default: m.NotFoundPage })))
const InvitePage = lazy(() => import('@/pages/InvitePage').then((m) => ({ default: m.InvitePage })))
const FollowActionPage = lazy(() => import('@/pages/FollowActionPage').then((m) => ({ default: m.FollowActionPage })))
const LegalPage = lazy(() => import('@/pages/LegalPage').then((m) => ({ default: m.LegalPage })))
const AdminDashboardPage = lazy(() => import('@/pages/admin/DashboardPage').then((m) => ({ default: m.AdminDashboardPage })))
const AdminIndicesPage = lazy(() => import('@/pages/admin/IndicesPage').then((m) => ({ default: m.AdminIndicesPage })))
const UsersPage = lazy(() => import('@/pages/admin/UsersPage').then((m) => ({ default: m.UsersPage })))

function PageLoading() {
  return (
    <div className="flex h-screen items-center justify-center">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
    </div>
  )
}

// Protected Route Component
function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return <PageLoading />
  }

  if (!isAuthenticated) {
    // Get the current path to redirect back after login
    // Send them back here after signing in. The API client adds the
    // "session expired" notice itself when a real session lapses; someone who
    // was never signed in should just see the login page.
    const currentPath = location.pathname + location.search
    const redirectUrl = `?redirect=${encodeURIComponent(currentPath)}`
    return <Navigate to={`/login${redirectUrl}`} replace />
  }

  return <>{children}</>
}

function App() {
  return (
    <>
      <Suspense fallback={<PageLoading />}>
        <Routes>
          {/* Public routes */}
          <Route path="/" element={<LandingPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/public/:slug" element={<PublicIndexPage />} />
          <Route path="/embed/:token" element={<PublicIndexPage embed />} />
          <Route path="/invite/:token" element={<InvitePage />} />
          <Route path="/follow/confirm/:token" element={<FollowActionPage action="confirm" />} />
          <Route path="/follow/unsubscribe/:token" element={<FollowActionPage action="unsubscribe" />} />
          <Route path="/terms" element={<LegalPage document="terms" />} />
          <Route path="/privacy" element={<LegalPage document="privacy" />} />
          <Route path="/refunds" element={<LegalPage document="refunds" />} />

          {/* Auth routes */}
          <Route element={<AuthLayout />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>

          {/* Password reset routes (standalone, no layout) */}
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />

          <Route element={<PricingLayout />}>
            <Route path="/pricing" element={<PricingPage />} />
          </Route>

          {/* Protected routes */}
          <Route
            element={
              <ProtectedRoute>
                <MainLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/indices" element={<IndicesPage />} />
            <Route path="/indices/new" element={<IndexBuilderPage />} />
            <Route path="/indices/:id" element={<IndexDetailPage />} />
            <Route path="/indices/:id/edit" element={<IndexBuilderPage />} />
            <Route path="/indices/:id/rebalancing" element={<RebalancingPage />} />
            <Route path="/indices/:id/analytics" element={<AnalyticsPage />} />
            <Route path="/backtests" element={<BacktestsPage />} />
            <Route path="/backtests/:id" element={<BacktestDetailPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/teams" element={<TeamsPage />} />
            <Route path="/data-sources" element={<DataSourcesPage />} />
            <Route path="/delivery" element={<DeliveryPage />} />
            <Route path="/embeds" element={<EmbedsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/payment/success" element={<PaymentSuccessPage />} />
            <Route path="/payment/cancel" element={<PaymentCancelPage />} />
            {/* Legacy redirects */}
            <Route path="/settings/data-sources" element={<Navigate to="/data-sources" replace />} />
            <Route path="/settings/delivery" element={<Navigate to="/delivery" replace />} />
            <Route path="/settings/embeds" element={<Navigate to="/embeds" replace />} />
          </Route>

          {/* Admin routes */}
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <AdminLayout />
              </AdminRoute>
            }
          >
            <Route path="dashboard" element={<AdminDashboardPage />} />
            <Route path="users" element={<UsersPage />} />
            <Route path="indices" element={<AdminIndicesPage />} />
            {/* Redirect /admin to dashboard */}
            <Route index element={<Navigate to="/admin/dashboard" replace />} />
          </Route>

          {/* Catch all */}
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>

      <Toaster />
    </>
  )
}

export default App
