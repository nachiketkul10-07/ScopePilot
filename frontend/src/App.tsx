import { AuthPage } from './pages/AuthPage';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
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

function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <WorkspaceProvider>
      <AppShell>{children}</AppShell>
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
        <Route
          path="/app/overview"
          element={
            <WorkspaceLayout>
              <OverviewPage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/new"
          element={
            <WorkspaceLayout>
              <NewAnalysisPage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/evidence"
          element={
            <WorkspaceLayout>
              <EvidenceReviewPage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/decisions"
          element={
            <WorkspaceLayout>
              <DecisionWorkspacePage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/brief"
          element={
            <WorkspaceLayout>
              <ProjectBriefPage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/compare"
          element={
            <WorkspaceLayout>
              <ScopeComparisonPage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/versions"
          element={
            <WorkspaceLayout>
              <VersionHistoryPage />
            </WorkspaceLayout>
          }
        />
        <Route
          path="/app/align"
          element={
            <WorkspaceLayout>
              <AlignmentPage />
            </WorkspaceLayout>
          }
        />
        <Route path="/app" element={<Navigate to="/app/overview" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
