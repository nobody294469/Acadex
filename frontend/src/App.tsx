import React, { Suspense, lazy } from "react"
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { AppShell } from "@/components/layout/AppShell"
import { ProtectedRoute } from "@/components/layout/ProtectedRoute"
import { AuthPage } from "@/features/auth/AuthPage"
import { DashboardPage } from "@/features/dashboard/DashboardPage"
import { LandingPage } from "@/features/public/LandingPage"
import { PrivacyTermsPage } from "@/features/public/PrivacyTermsPage"

const AccountSettingsPage = lazy(() =>
  import("@/features/account/AccountSettingsPage").then((m) => ({ default: m.AccountSettingsPage }))
)
const AdminDashboardPage = lazy(() =>
  import("@/features/admin/AdminDashboardPage").then((m) => ({ default: m.AdminDashboardPage }))
)

const SubjectWorkspacePage = lazy(() =>
  import("@/features/subjects/SubjectWorkspacePage").then((m) => ({ default: m.SubjectWorkspacePage }))
)
const CreateSubjectSyllabusPage = lazy(() =>
  import("@/features/subjects/CreateSubjectSyllabusPage").then((m) => ({ default: m.CreateSubjectSyllabusPage }))
)

const RouteFallback: React.FC = () => (
  <div className="py-12 text-center text-sm" style={{ color: "var(--text-muted)" }}>
    Loading workspace...
  </div>
)

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/welcome" element={<LandingPage />} />
          <Route path="/privacy" element={<PrivacyTermsPage mode="privacy" />} />
          <Route path="/terms" element={<PrivacyTermsPage mode="terms" />} />
          <Route path="/login" element={<AuthPage />} />

          <Route element={<ProtectedRoute />}>
            <Route
              path="/settings"
              element={
                <AppShell>
                  <Suspense fallback={<RouteFallback />}>
                    <AccountSettingsPage />
                  </Suspense>
                </AppShell>
              }
            />
            <Route
              path="/admin"
              element={
                <AppShell>
                  <Suspense fallback={<RouteFallback />}>
                    <AdminDashboardPage />
                  </Suspense>
                </AppShell>
              }
            />
            <Route
              path="/"
              element={
                <AppShell>
                  <DashboardPage />
                </AppShell>
              }
            />
            <Route
              path="/subjects/new"
              element={
                <AppShell>
                  <Suspense fallback={<RouteFallback />}>
                    <CreateSubjectSyllabusPage />
                  </Suspense>
                </AppShell>
              }
            />
            <Route
              path="/subjects/:subjectId"
              element={
                <AppShell>
                  <Suspense fallback={<RouteFallback />}>
                    <SubjectWorkspacePage />
                  </Suspense>
                </AppShell>
              }
            />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
