import React, { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Bell,
  Compass,
  FileCheck2,
  FilePlus2,
  GitBranch,
  GitCompare,
  History,
  LayoutDashboard,
  Menu,
  Quote,
  Search,
  X,
} from 'lucide-react';
import { BrandLogo } from './BrandLogo';
import { GuidedDemoPanel } from './GuidedDemoPanel';
import { useWorkspace } from '../context/WorkspaceContext';

const NAV_ITEMS = [
  { to: '/app/overview', label: 'Overview', icon: LayoutDashboard },
  { to: '/app/new', label: 'New Analysis', icon: FilePlus2 },
  { to: '/app/evidence', label: 'Evidence Review', icon: Quote },
  { to: '/app/decisions', label: 'Decision Workspace', icon: GitBranch },
  { to: '/app/brief', label: 'Project Brief', icon: FileCheck2 },
  { to: '/app/compare', label: 'Scope Comparison', icon: GitCompare },
  { to: '/app/versions', label: 'Version History', icon: History },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const {
    user,
    requests,
    activeRequest,
    selectRequest,
    auditEvents,
    searchQuery,
    setSearchQuery,
    demoPanelOpen,
    setDemoPanelOpen,
    toasts,
    dismissToast,
  } = useWorkspace();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const currentNav = NAV_ITEMS.find((n) => location.pathname.startsWith(n.to));

  const sidebarContent = (
    <div className="h-full flex flex-col text-white">
      <div className="h-16 px-5 flex items-center justify-between border-b border-white/10 shrink-0">
        <Link to="/" className="hover:opacity-95 transition-opacity">
          <BrandLogo dark />
        </Link>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="lg:hidden p-1.5 rounded-lg hover:bg-white/10"
          aria-label="Close navigation"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Project Selector */}
      <div className="px-4 py-4 border-b border-white/10">
        <label htmlFor="project-select" className="block text-[10px] font-mono uppercase tracking-wider text-teal-border/90 mb-1.5">
          Active Project
        </label>
        <select
          id="project-select"
          value={activeRequest?.id || ''}
          onChange={(e) => selectRequest(e.target.value)}
          className="w-full h-9 rounded-lg bg-white/10 border border-white/20 text-white text-xs font-medium px-2.5 focus:bg-white/15 focus:outline-none"
        >
          {requests.length === 0 && <option value="" className="text-navy">No projects yet</option>}
          {requests.map((r) => (
            <option key={r.id} value={r.id} className="text-navy">
              {r.title}
            </option>
          ))}
        </select>
      </div>

      <nav className="flex-1 px-3 py-4 flex flex-col gap-1 overflow-y-auto" aria-label="Workspace navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-white text-navy shadow-sm'
                    : 'text-white/85 hover:bg-white/10 hover:text-white'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{item.label}</span>
              {item.to === '/app/decisions' && (activeRequest?.counts?.open_decisions ?? 0) > 0 && (
                <span className="ml-auto text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-unclear text-white">
                  {activeRequest?.counts.open_decisions}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Bottom demo guide toggle + user badge */}
      <div className="p-4 border-t border-white/10 flex flex-col gap-3 shrink-0">
        {!demoPanelOpen && (
          <button
            type="button"
            onClick={() => setDemoPanelOpen(true)}
            className="w-full flex items-center justify-center gap-1.5 h-8 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-semibold transition-colors"
          >
            <Compass className="w-3.5 h-3.5 text-teal-border" />
            <span>Show Demo Guide</span>
          </button>
        )}
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-full bg-white/20 flex items-center justify-center text-xs font-bold shrink-0">
            {(user?.name || 'D')[0].toUpperCase()}
          </span>
          <div className="min-w-0">
            <div className="text-xs font-semibold truncate">{user?.name || 'Demo Reviewer'}</div>
            <div className="text-[11px] text-white/70 truncate">{user?.email || 'demo@scopepilot.app'}</div>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-canvas">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sidebar-gradient sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-navy/50" onClick={() => setMobileMenuOpen(false)} />
          <aside className="relative w-72 max-w-[85vw] h-full sidebar-gradient shadow-elevated z-10">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Header */}
        <header className="sticky top-0 z-30 h-16 bg-surface border-b border-line px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg text-navy hover:bg-canvas"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-xs text-ink-muted">
                <Link to="/app/overview" className="hover:text-navy truncate max-w-[160px] sm:max-w-[260px]">
                  {activeRequest?.client_name || 'Workspace'}
                </Link>
                <span>/</span>
                <span className="font-semibold text-navy truncate">{currentNav?.label || 'ScopePilot'}</span>
              </div>
              <div className="text-sm font-semibold text-navy truncate hidden sm:block">
                {activeRequest?.title || 'Select or create a project'}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {/* Functional filter search */}
            <div className="relative hidden md:block">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter findings & items..."
                aria-label="Filter findings and items"
                className="h-9 w-52 pl-8 pr-3 rounded-lg border border-line bg-canvas text-xs text-navy placeholder:text-muted focus:bg-white focus:border-teal transition-colors"
              />
            </div>

            {/* Real audit notifications popover */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="Recent audit notifications"
                className="relative w-9 h-9 rounded-lg border border-line bg-surface hover:bg-canvas flex items-center justify-center text-navy transition-colors"
              >
                <Bell className="w-4 h-4" />
                {auditEvents.length > 0 && (
                  <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-teal" />
                )}
              </button>

              {notifOpen && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setNotifOpen(false)} />
                  <div className="absolute right-0 mt-2 w-80 bg-surface border border-line rounded-xl shadow-elevated z-20 overflow-hidden">
                    <div className="px-4 py-2.5 border-b border-line flex items-center justify-between">
                      <span className="text-xs font-semibold text-navy">Recent Activity</span>
                      <Link
                        to="/app/versions"
                        onClick={() => setNotifOpen(false)}
                        className="text-[11px] font-semibold text-teal-dark hover:underline"
                      >
                        Full history
                      </Link>
                    </div>
                    <div className="max-h-72 overflow-y-auto divide-y divide-line">
                      {auditEvents.slice(0, 6).map((ev) => (
                        <div key={ev.id} className="px-4 py-2.5">
                          <div className="text-xs text-navy font-medium leading-snug">{ev.summary}</div>
                          <div className="text-[10px] text-ink-muted mt-1 font-mono">
                            {ev.action} · {new Date(ev.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                          </div>
                        </div>
                      ))}
                      {auditEvents.length === 0 && (
                        <div className="px-4 py-6 text-center text-xs text-ink-muted">No recorded events yet.</div>
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        {/* Page Body with crisp 180ms route transition */}
        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
          >
            {children}
          </motion.div>
        </main>
      </div>

      {/* Floating Toasts */}
      <div className="fixed top-20 right-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto rounded-xl border px-4 py-3 shadow-elevated text-xs font-medium flex items-center justify-between gap-3 ${
              t.type === 'success'
                ? 'bg-confirmed-bg border-confirmed-border text-confirmed-text'
                : t.type === 'error'
                  ? 'bg-missing-bg border-missing-border text-missing-text'
                  : 'bg-info-bg border-info-border text-info-text'
            }`}
          >
            <span>{t.message}</span>
            <button type="button" onClick={() => dismissToast(t.id)} className="opacity-70 hover:opacity-100">
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Judge Demo Guide */}
      <GuidedDemoPanel />
    </div>
  );
}
