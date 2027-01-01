import { lazy, Suspense } from 'react';
import { AuthPage } from './pages/AuthPage';
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { CustomCursor } from './components/CustomCursor';
import { WorkspaceProvider } from './context/WorkspaceContext';
import { LandingPage } from './pages/LandingPage';
import { OverviewPage } from './pages/OverviewPage';
import { ClientAlignPage } from './pages/ClientAlignPage';

const NewAnalysisPage = lazy(() => import('./pages/NewAnalysisPage').then(m => ({default:m.NewAnalysisPage})));
const EvidenceReviewPage = lazy(() => import('./pages/EvidenceReviewPage').then(m => ({default:m.EvidenceReviewPage})));
const DecisionWorkspacePage = lazy(() => import('./pages/DecisionWorkspacePage').then(m => ({default:m.DecisionWorkspacePage})));
const ProjectBriefPage = lazy(() => import('./pages/ProjectBriefPage').then(m => ({default:m.ProjectBriefPage})));
const ScopeComparisonPage = lazy(() => import('./pages/ScopeComparisonPage').then(m => ({default:m.ScopeComparisonPage})));
const VersionHistoryPage = lazy(() => import('./pages/VersionHistoryPage').then(m => ({default:m.VersionHistoryPage})));
const AlignmentPage = lazy(() => import('./pages/AlignmentPage').then(m => ({default:m.AlignmentPage})));

function WorkspaceLayout() {
  return (
    <WorkspaceProvider>
      <AppShell>
        <Suspense fallback={<p role="status" className="text-sm text-ink-muted">Opening project…</p>}>
          <Outlet />
        </Suspense>
      </AppShell>
    </WorkspaceProvider>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <Routes><Route path="/" element={<CustomCursor />} /><Route path="*" element={null} /></Routes>
      <Routes>
        <Route path="/login" element={<AuthPage />} />
        <Route path="/register" element={<AuthPage key="register" register />} />
        <Route path="/align/:token" element={<ClientAlignPage />} />
        <Route path="/" element={<LandingPage />} />

        <Route path="/app" element={<WorkspaceLayout />}>
          <Route index element={<Navigate to="overview" replace />} />
          <Route path="overview" element={<OverviewPage />} />
          <Route path="new" element={<NewAnalysisPage />} />
          <Route path="evidence" element={<EvidenceReviewPage />} />
          <Route path="decisions" element={<DecisionWorkspacePage />} />
          <Route path="brief" element={<ProjectBriefPage />} />
          <Route path="compare" element={<ScopeComparisonPage />} />
          <Route path="versions" element={<VersionHistoryPage />} />
          <Route path="align" element={<AlignmentPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
