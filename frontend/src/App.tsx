import { AnimatePresence } from "framer-motion";
import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { PageSkeleton } from "./components/ui/States";
import { homePathFor, postOnboardingPath, useAuth } from "./context/AuthContext";
import { AppShell } from "./layouts/AppShell";
import type { Role } from "./services/types";

const Landing = lazy(() => import("./pages/landing/LandingPage"));
const ModelCardPage = lazy(() => import("./pages/ModelCardPage"));
const LoginPage = lazy(() => import("./pages/auth/LoginPage"));
const RegisterPage = lazy(() => import("./pages/auth/RegisterPage"));
const OnboardingPage = lazy(() => import("./pages/onboarding/OnboardingPage"));
const OverviewPage = lazy(() => import("./pages/student/OverviewPage"));
const InsightPage = lazy(() => import("./pages/student/InsightPage"));
const DataPage = lazy(() => import("./pages/student/DataPage"));
const PlanPage = lazy(() => import("./pages/student/PlanPage"));
const ProgressPage = lazy(() => import("./pages/student/ProgressPage"));
const AlertsPage = lazy(() => import("./pages/student/AlertsPage"));
const ReportsPage = lazy(() => import("./pages/student/ReportsPage"));
const ReportDetailPage = lazy(() => import("./pages/student/ReportDetailPage"));
const ProfilePage = lazy(() => import("./pages/student/ProfilePage"));
const FacultyOverviewPage = lazy(() => import("./pages/faculty/FacultyOverviewPage"));
const FacultySubjectsPage = lazy(() => import("./pages/faculty/FacultySubjectsPage"));
const FacultyStudentsPage = lazy(() => import("./pages/faculty/FacultyStudentsPage"));
const AdminSettingsPage = lazy(() => import("./pages/admin/AdminSettingsPage"));
const AdminModelsPage = lazy(() => import("./pages/admin/AdminModelsPage"));
const AdminClassesPage = lazy(() => import("./pages/admin/AdminClassesPage"));
const AdminIntegrationPage = lazy(() => import("./pages/admin/AdminIntegrationPage"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage"));

function FullScreenLoader() {
  return (
    <div className="grid min-h-dvh place-items-center" role="status" aria-label="Loading">
      <div className="relative size-10">
        <span className="absolute inset-0 rounded-full border-2 border-line-strong" />
        <span className="absolute inset-0 animate-spin rounded-full border-2 border-transparent border-t-signal-line" />
      </div>
    </div>
  );
}

function RequireRole({ role, children, allowOnboarding = false }: { role: Role; children: ReactNode; allowOnboarding?: boolean }) {
  const { status, user } = useAuth();
  const location = useLocation();
  if (status === "loading") return <FullScreenLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (user.role !== role) return <Navigate to={homePathFor(user)} replace />;
  if (role === "student" && !allowOnboarding && user.needs_onboarding) return <Navigate to="/onboarding" replace />;
  if (role === "student" && allowOnboarding && !user.needs_onboarding) return <Navigate to={postOnboardingPath()} replace />;
  return <>{children}</>;
}

function GuestOnly({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();
  if (status === "loading") return <FullScreenLoader />;
  if (user) return <Navigate to={homePathFor(user)} replace />;
  return <>{children}</>;
}

export function App() {
  const location = useLocation();
  return (
    <Suspense fallback={<FullScreenLoader />}>
      <AnimatePresence mode="wait">
        <Routes location={location} key={location.pathname.split("/")[1]}>
          <Route path="/" element={<Landing />} />
          <Route path="/model" element={<ModelCardPage />} />
          <Route path="/login" element={<GuestOnly><LoginPage /></GuestOnly>} />
          <Route path="/register" element={<GuestOnly><RegisterPage /></GuestOnly>} />
          <Route path="/onboarding" element={<RequireRole role="student" allowOnboarding><OnboardingPage /></RequireRole>} />

          <Route path="/app" element={<RequireRole role="student"><AppShell area="student" /></RequireRole>}>
            <Route index element={<Suspense fallback={<PageSkeleton />}><OverviewPage /></Suspense>} />
            <Route path="insight" element={<Suspense fallback={<PageSkeleton />}><InsightPage /></Suspense>} />
            <Route path="data" element={<Suspense fallback={<PageSkeleton />}><DataPage /></Suspense>} />
            <Route path="plan" element={<Suspense fallback={<PageSkeleton />}><PlanPage /></Suspense>} />
            <Route path="progress" element={<Suspense fallback={<PageSkeleton />}><ProgressPage /></Suspense>} />
            <Route path="alerts" element={<Suspense fallback={<PageSkeleton />}><AlertsPage /></Suspense>} />
            <Route path="reports" element={<Suspense fallback={<PageSkeleton />}><ReportsPage /></Suspense>} />
            <Route path="reports/:reportId" element={<Suspense fallback={<PageSkeleton />}><ReportDetailPage /></Suspense>} />
            <Route path="profile" element={<Suspense fallback={<PageSkeleton />}><ProfilePage /></Suspense>} />
          </Route>

          <Route path="/faculty" element={<RequireRole role="faculty"><AppShell area="faculty" /></RequireRole>}>
            <Route index element={<Suspense fallback={<PageSkeleton />}><FacultyOverviewPage /></Suspense>} />
            <Route path="subjects" element={<Suspense fallback={<PageSkeleton />}><FacultySubjectsPage /></Suspense>} />
            <Route path="students" element={<Suspense fallback={<PageSkeleton />}><FacultyStudentsPage /></Suspense>} />
          </Route>

          <Route path="/admin" element={<RequireRole role="admin"><AppShell area="admin" /></RequireRole>}>
            <Route index element={<Suspense fallback={<PageSkeleton />}><AdminSettingsPage /></Suspense>} />
            <Route path="classes" element={<Suspense fallback={<PageSkeleton />}><AdminClassesPage /></Suspense>} />
            <Route path="models" element={<Suspense fallback={<PageSkeleton />}><AdminModelsPage /></Suspense>} />
            <Route path="integration" element={<Suspense fallback={<PageSkeleton />}><AdminIntegrationPage /></Suspense>} />
          </Route>

          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </AnimatePresence>
    </Suspense>
  );
}
