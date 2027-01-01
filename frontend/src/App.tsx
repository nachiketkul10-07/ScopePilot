import { AuthPage } from './pages/AuthPage';
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { CustomCursor } from './components/CustomCursor';
import { WorkspaceProvider } from './context/WorkspaceContext';
import { LandingPage } from './pages/LandingPage';
import { OverviewPage } from './pages/OverviewPage';
import { NewAnalysisPage } from './pages/NewAnalysisPage';
import { EvidenceReviewPage } from './pages/EvidenceReviewPage';
import { DecisionWorkspacePage } from './pages/DecisionWorkspacePage';
import { ProjectBriefPage } from './pages/ProjectBriefPage';
import { ScopeComparisonPage } from './pages/ScopeComparisonPage';
import { VersionHistoryPage } from './pages/VersionHistoryPage';
import { AlignmentPage } from './pages/AlignmentPage';
import { ClientAlignPage } from './pages/ClientAlignPage';

function WorkspaceLayout() {
  return (
    <WorkspaceProvider>
      <AppShell>
        <Outlet />
      </AppShell>
    </WorkspaceProvider>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <CustomCursor />
      <Routes>
        <Route path="/login" element={<AuthPage />} />
        <Route path="/register" element={<AuthPage register />} />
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
