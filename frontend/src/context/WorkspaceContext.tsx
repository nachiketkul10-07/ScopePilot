import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { api, ApiError, getStoredToken, setStoredToken } from '../lib/api';
import type { AuditEvent, Finding, RequestSummary, User } from '../types/api';

interface Toast {
  id: string;
  type: 'success' | 'error' | 'info';
  message: string;
}

interface WorkspaceContextValue {
  user: User | null;
  requests: RequestSummary[];
  activeRequest: RequestSummary | null;
  activeRequestId: string | null;
  auditEvents: AuditEvent[];
  loading: boolean;
  error: string | null;
  searchQuery: string;
  demoPanelOpen: boolean;
  setSearchQuery: (q: string) => void;
  setDemoPanelOpen: (open: boolean) => void;
  selectRequest: (id: string) => void;
  refreshWorkspace: (preferredId?: string) => Promise<void>;
  resetDemoProject: () => Promise<void>;
  openAnalysis: (project: RequestSummary, findings: Finding[]) => void;
  takeFindings: (id: string) => Finding[] | undefined;
  refreshProject: (id: string) => Promise<void>;
  pushToast: (type: Toast['type'], message: string) => void;
  toasts: Toast[];
  dismissToast: (id: string) => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined);
const ACTIVE_REQ_KEY = 'scopepilot_active_request';

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(() => {
    try {
      return getStoredToken()
        ? JSON.parse(localStorage.getItem('scopepilot_user') || 'null')
        : null;
    } catch {
      return null;
    }
  });
  const [requests, setRequests] = useState<RequestSummary[]>([]);
  const [activeRequestId, setActiveRequestId] = useState<string | null>(
    localStorage.getItem(ACTIVE_REQ_KEY),
  );
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [demoPanelOpen, setDemoPanelOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const refreshSequence = useRef(0);
  const initialEvidence = useRef<{ id: string; rows: Finding[] } | null>(null);
  const takeFindings = useCallback((id: string) => {
    const saved = initialEvidence.current;
    initialEvidence.current = null;
    return saved?.id === id ? saved.rows : undefined;
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (type: Toast['type'], message: string) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, type, message }]);
      window.setTimeout(() => dismissToast(id), 4200);
    },
    [dismissToast],
  );

  const ensureSession = useCallback(async () => {
    if (!getStoredToken()) {
      const res = await api.demoSession();
      setStoredToken(res.access_token);
      setUser(res.user);
      localStorage.setItem('scopepilot_user', JSON.stringify(res.user));
      return null;
    }
  }, []);

  const refreshWorkspace = useCallback(
    async (preferredId?: string) => {
      const sequence = ++refreshSequence.current;
      setError(null);
      try {
        await ensureSession();
        await Promise.all([
          api.listRequests().then((reqs) => {
            if (refreshSequence.current !== sequence) return;
            setRequests(reqs);
            const selected = preferredId && reqs.some((r) => r.id === preferredId)
              ? preferredId
              : activeRequestId && reqs.some((r) => r.id === activeRequestId)
                ? activeRequestId
                : reqs[0]?.id || null;
            setActiveRequestId(selected);
            if (selected) localStorage.setItem(ACTIVE_REQ_KEY, selected);
            else localStorage.removeItem(ACTIVE_REQ_KEY);
            // The project is usable as soon as its data arrives; audit notifications load independently.
            setLoading(false);
          }),
          api.listAudit().then((audits) => {
            if (refreshSequence.current === sequence) setAuditEvents(audits);
          }),
        ]);
      } catch (err) {
        if (refreshSequence.current !== sequence) return;
        if (err instanceof ApiError && err.status === 401) {
          // Invalidate any other response still in flight before clearing the session.
          refreshSequence.current += 1;
          setStoredToken(null);
          localStorage.removeItem('scopepilot_user');
          localStorage.removeItem(ACTIVE_REQ_KEY);
          setUser(null);
          window.location.assign('/login');
          return;
        }
        const msg = err instanceof Error ? err.message : 'Failed to load workspace.';
        setError(msg);
      } finally {
        if (refreshSequence.current === sequence) setLoading(false);
      }
    },
    [activeRequestId, ensureSession],
  );

  useEffect(() => {
    refreshWorkspace();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectRequest = useCallback((id: string) => {
    setSearchQuery('');
    setActiveRequestId(id);
    localStorage.setItem(ACTIVE_REQ_KEY, id);
  }, []);

  const openAnalysis = useCallback((project: RequestSummary, rows: Finding[]) => {
    refreshSequence.current += 1;
    initialEvidence.current = { id: project.id, rows };
    setRequests(previous => [project, ...previous.filter(p => p.id !== project.id)]);
    setLoading(false);
    setError(null);
    setSearchQuery('');
    selectRequest(project.id);
  }, [selectRequest]);

  const latestProjectRead = useRef(new Map<string, number>());
  const refreshProject = useCallback(async (id: string) => {
    const sequence = (latestProjectRead.current.get(id) ?? 0) + 1;
    latestProjectRead.current.set(id, sequence);
    const workspace = refreshSequence.current;
    const updated = await api.getRequest(id);
    if (latestProjectRead.current.get(id) !== sequence || workspace !== refreshSequence.current) return;
    setRequests(previous => previous.map(p => p.id === id ? updated : p));
    void api.listAudit().then(events => {
      if (workspace === refreshSequence.current && latestProjectRead.current.get(id) === sequence) {
        setAuditEvents(events);
      }
    }).catch(() => {});
  }, []);

  const resetDemoProject = useCallback(async () => {
    try {
      setLoading(true);
      const demo = await api.resetDemo();
      await refreshWorkspace(demo.id);
      pushToast('success', 'Hearth & Crumb Bakery demo reset to initial state.');
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to reset demo project.');
    } finally {
      setLoading(false);
    }
  }, [pushToast, refreshWorkspace]);

  const activeRequest = requests.find((r) => r.id === activeRequestId) || requests[0] || null;

  return (
    <WorkspaceContext.Provider
      value={{
        user,
        requests,
        activeRequest,
        activeRequestId: activeRequest?.id || null,
        auditEvents,
        loading,
        error,
        searchQuery,
        demoPanelOpen,
        setSearchQuery,
        setDemoPanelOpen,
        selectRequest,
        refreshWorkspace,
        refreshProject,
        openAnalysis,
        takeFindings,
        resetDemoProject,
        pushToast,
        toasts,
        dismissToast,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used inside WorkspaceProvider');
  return ctx;
}
