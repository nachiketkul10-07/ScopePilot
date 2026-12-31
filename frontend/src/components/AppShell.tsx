import React, { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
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
  PanelLeftClose,
  PanelLeftOpen,
  Quote,
  Search,
  X,
} from 'lucide-react';
import { BrandLogo } from './BrandLogo';
import { GuidedDemoPanel } from './GuidedDemoPanel';
import { useWorkspace } from '../context/WorkspaceContext';

const NAV_GROUPS = [
  {
    label: 'Workflow',
    items: [
      { to: '/app/overview', label: 'Overview', icon: LayoutDashboard },
      { to: '/app/new', label: 'New Analysis', icon: FilePlus2 },
      { to: '/app/evidence', label: 'Evidence Review', icon: Quote },
      { to: '/app/decisions', label: 'Decision Workspace', icon: GitBranch },
    ],
  },
  {
    label: 'Governance',
    items: [
      { to: '/app/brief', label: 'Project Brief', icon: FileCheck2 },
      { to: '/app/compare', label: 'Scope Comparison', icon: GitCompare },
      { to: '/app/versions', label: 'Version History', icon: History },
    ],
  },
];

const ALL_NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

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
  const [collapsed, setCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const currentNav = ALL_NAV_ITEMS.find((n) => location.pathname.startsWith(n.to));

  const renderSidebarContent = (isMobile = false) => {
    const isNarrow = collapsed && !isMobile;

    return (
      <div className="h-full flex flex-col text-surface relative overflow-hidden">
        {/* Subtle decorative ambient sheen */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-16 -right-16 w-48 h-48 rounded-full opacity-20 blur-3xl"
          style={{ background: '#D9BFA5' }}
        />

        {/* Brand Header */}
        <div
          className={`h-16 border-b border-white/10 shrink-0 flex items-center relative z-10 ${
            isNarrow ? 'justify-center px-2' : 'justify-between px-4'
          }`}
        >
          {isNarrow ? (
            <Link to="/" title="ScopePilot" className="w-9 h-9 rounded-xl bg-surface flex items-center justify-center shadow-sm hover:scale-105 transition-transform">
              <img src="/scopepilot-favicon.png" alt="ScopePilot" className="w-6 h-6 object-contain" />
            </Link>
          ) : (
            <Link to="/" className="hover:opacity-95 transition-opacity">
              <BrandLogo dark />
            </Link>
          )}

          {isMobile ? (
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              className="p-1.5 rounded-lg hover:bg-white/10 text-surface"
              aria-label="Close navigation"
            >
              <X className="w-5 h-5" />
            </button>
          ) : !isNarrow ? (
            <button
              type="button"
              onClick={() => setCollapsed(true)}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
              className="p-1.5 rounded-lg text-white/65 hover:text-white hover:bg-white/10 transition-colors"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          ) : null}
        </div>

        {/* Expand button when collapsed */}
        {isNarrow && (
          <div className="flex justify-center pt-3 relative z-10">
            <button
              type="button"
              onClick={() => setCollapsed(false)}
              aria-label="Expand sidebar"
              title="Expand sidebar"
              className="w-9 h-9 rounded-xl flex items-center justify-center text-white/75 hover:text-white hover:bg-white/10 transition-colors"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Glass-Inset Active Project Switcher */}
        {!isNarrow && (
          <div className="px-4 py-4 border-b border-white/10 relative z-10">
            <div className="flex items-center justify-between mb-1.5">
              <label
                htmlFor="project-select"
                className="text-[10px] font-mono uppercase tracking-[0.14em] text-teal-border/90 font-semibold"
              >
                Active Project
              </label>
              {activeRequest && (
                <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.5 rounded-full bg-white/10 text-teal-border">
                  <span className="w-1.5 h-1.5 rounded-full bg-confirmed" />
                  {activeRequest.latest_version_number ? `v${activeRequest.latest_version_number}` : 'Draft'}
                </span>
              )}
            </div>
            <select
              id="project-select"
              value={activeRequest?.id || ''}
              onChange={(e) => selectRequest(e.target.value)}
              className="w-full h-9 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 text-white text-xs font-medium px-2.5 focus:bg-white/15 focus:border-teal-border/60 focus:outline-none transition-colors"
            >
              {requests.length === 0 && (
                <option value="" className="text-navy">No projects yet</option>
              )}
              {requests.map((r) => (
                <option key={r.id} value={r.id} className="text-navy">
                  {r.title}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Grouped Navigation with Sliding Active Pill (layoutId) */}
        <nav className="flex-1 px-3 py-4 flex flex-col gap-5 overflow-y-auto relative z-10" aria-label="Workspace navigation">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="flex flex-col gap-1">
              {!isNarrow && (
                <div className="px-3 mb-1 text-[10px] font-mono font-semibold uppercase tracking-[0.16em] text-white/45">
                  {group.label}
                </div>
              )}
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive = location.pathname.startsWith(item.to);
                const openCount =
                  item.to === '/app/decisions' ? activeRequest?.counts?.open_decisions ?? 0 : 0;

                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    title={isNarrow ? item.label : undefined}
                    onClick={() => setMobileMenuOpen(false)}
                    className="relative block rounded-xl group"
                  >
                    {/* Animated sliding active pill */}
                    {isActive && (
                      <motion.span
                        layoutId={isMobile ? 'mobileActivePill' : 'desktopActivePill'}
                        transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                        className="absolute inset-0 rounded-xl bg-surface shadow-elevated"
                      />
                    )}

                    <motion.span
                      whileHover={{ x: isNarrow ? 0 : 2 }}
                      transition={{ duration: 0.14 }}
                      className={`relative z-10 flex items-center ${
                        isNarrow ? 'justify-center px-2 py-2.5' : 'gap-3 px-3 py-2.5'
                      } text-[13px] font-medium transition-colors ${
                        isActive ? 'text-navy font-semibold' : 'text-white/80 group-hover:text-white'
                      }`}
                    >
                      <span
                        className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 transition-colors ${
                          isActive
                            ? 'bg-teal/12 text-teal'
                            : 'bg-white/5 text-white/75 group-hover:bg-white/15 group-hover:text-white'
                        }`}
                      >
                        <Icon className="w-4 h-4" />
                      </span>
                      {!isNarrow && <span className="truncate">{item.label}</span>}
                      {!isNarrow && openCount > 0 && (
                        <span
                          className={`ml-auto inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 text-[10px] font-bold rounded-full ${
                            isActive ? 'bg-unclear text-surface' : 'bg-unclear text-surface shadow-sm'
                          }`}
                        >
                          {openCount}
                        </span>
                      )}
                      {isNarrow && openCount > 0 && (
                        <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-unclear ring-2 ring-navy-deep" />
                      )}
                    </motion.span>
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>

        {/* Bottom Demo Guide Toggle + User Card */}
        <div className="p-3 border-t border-white/10 flex flex-col gap-2.5 shrink-0 relative z-10">
          {!demoPanelOpen && !isNarrow && (
            <button
              type="button"
              onClick={() => setDemoPanelOpen(true)}
              className="w-full flex items-center justify-center gap-1.5 h-8 rounded-xl bg-white/10 hover:bg-white/20 border border-white/10 text-xs font-semibold transition-colors"
            >
              <Compass className="w-3.5 h-3.5 text-teal-border" />
              <span>Show Demo Guide</span>
            </button>
          )}
          <div
            className={`rounded-xl bg-white/8 border border-white/10 flex items-center ${
              isNarrow ? 'justify-center p-2' : 'gap-2.5 p-2.5'
            }`}
          >
            <span className="relative w-8 h-8 rounded-full bg-gradient-to-br from-teal-border/30 to-white/15 border border-white/25 flex items-center justify-center text-xs font-bold shrink-0">
              {(user?.name || 'D')[0].toUpperCase()}
              <span className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-confirmed border-2 border-navy-deep" />
            </span>
            {!isNarrow && (
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate text-white">{user?.name || 'Demo Reviewer'}</div>
                <div className="text-[10px] text-white/65 truncate">{user?.email || 'demo@scopepilot.app'}</div>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="min-h-screen flex bg-canvas">
      {/* Desktop Animated Collapsible Sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 78 : 268 }}
        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
        className="hidden lg:block shrink-0 sidebar-gradient sticky top-0 h-screen shadow-elevated z-30"
      >
        {renderSidebarContent(false)}
      </motion.aside>

      {/* Mobile Sidebar Drawer with smooth spring slide */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 bg-navy/55 backdrop-blur-[2px]"
              onClick={() => setMobileMenuOpen(false)}
            />
            <motion.aside
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'spring', stiffness: 360, damping: 34 }}
              className="relative w-72 max-w-[85vw] h-full sidebar-gradient shadow-elevated z-10"
            >
              {renderSidebarContent(true)}
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main content area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Header */}
        <header className="sticky top-0 z-20 h-16 bg-surface/95 backdrop-blur-md border-b border-line px-4 sm:px-6 flex items-center justify-between gap-4">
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
