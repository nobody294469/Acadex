import React, { Suspense, lazy } from "react"
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { AppShell } from "@/components/layout/AppShell"
import { ProtectedRoute } from "@/components/layout/ProtectedRoute"
import { AuthPage } from "@/features/auth/AuthPage"
import { DashboardPage } from "@/features/dashboard/DashboardPage"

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
          <Route path="/login" element={<AuthPage />} />

          <Route element={<ProtectedRoute />}>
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
