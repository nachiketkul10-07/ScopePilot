import React, { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Bell,
  Check,
  ChevronsUpDown,
  Compass,
  FileCheck2,
  FilePlus2,
  GitBranch,
  GitCompare,
  Handshake,
  History,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Quote,
  Search,
  X,
} from 'lucide-react';
import { api, setStoredToken } from '../lib/api';
import { BrandLogo } from './BrandLogo';
import { GuidedDemoPanel } from './GuidedDemoPanel';
import { DecisionProgress } from './DecisionProgress';
import { useWorkspace } from '../context/WorkspaceContext';

import { Sun, Moon } from 'lucide-react';
import { Progress } from './Progress';
import '../workspace.css';

const NAV_GROUPS = [
  {
    label: 'Workflow',
    items: [
      { to: '/app/overview', label: 'Overview', icon: LayoutDashboard, step: '01' },
      { to: '/app/new', label: 'New Analysis', icon: FilePlus2, step: '02' },
      { to: '/app/evidence', label: 'Evidence Review', icon: Quote, step: '03' },
      { to: '/app/decisions', label: 'Decision Workspace', icon: GitBranch, step: '04' },
    ],
  },
  {
    label: 'Brief & changes',
    items: [
      { to: '/app/brief', label: 'Project Brief', icon: FileCheck2, step: '05' },
      { to: '/app/compare', label: 'Scope Comparison', icon: GitCompare, step: '06' },
      { to: '/app/versions', label: 'Version History', icon: History, step: '07' },
      { to: '/app/align', label: 'Alignment', icon: Handshake, step: '08' },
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
    pushToast,
    dismissToast,
  } = useWorkspace();
  const location = useLocation();
  const [dark, setDark] = useState(() => localStorage.getItem('scopepilot_theme') === 'dark');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);

  const currentNav = ALL_NAV_ITEMS.find((n) => location.pathname.startsWith(n.to));
  const counts = activeRequest?.counts;
  const needsDecisions = ['/app/decisions', '/app/brief', '/app/align'].includes(currentNav?.to ?? '');
  const pending = activeRequest?.decision_job_id;
  const isDemoUser = Boolean(user?.email?.toLowerCase().endsWith('@scopepilot.invalid'));
  const readKey = `scopepilot_read_${user?.id || 'demo'}`;
  const [readIds, setReadIds] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(readKey) || '[]');
    } catch {
      return [];
    }
  });
  const [showActivity, setShowActivity] = useState(false);
  const unreadCount = auditEvents.filter(ev => !readIds.includes(ev.id)).length;
  const groupedEvents = auditEvents.reduce((groups, ev) => {
    const key = `${ev.action}:${ev.summary}`;
    const existing = groups.find(g => g.key === key);
    if (existing) existing.count += 1;
    else groups.push({ key, event: ev, count: 1 });
    return groups;
  }, [] as { key: string; event: typeof auditEvents[number]; count: number }[]);

  const markAllRead = () => {
    const ids = auditEvents.map(ev => ev.id);
    setReadIds(ids);
    localStorage.setItem(readKey, JSON.stringify(ids));
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch (error) {
      pushToast('error', error instanceof Error ? error.message : 'Unable to sign out.');
      return;
    }
    if (user) sessionStorage.removeItem('scopepilot_draft_'+user.id);
    setStoredToken(null);
    localStorage.removeItem('scopepilot_user');
    localStorage.removeItem('scopepilot_active_request');
    window.location.assign('/login');
  };


  // Live milestone completion state derived directly from backend counts
  const stageDone: Record<string, boolean> = {
    '/app/overview': Boolean(activeRequest),
    '/app/new': Boolean(activeRequest && counts && counts.findings_total > 0),
    '/app/evidence': Boolean(counts && counts.findings_total > 0 && counts.reviewed === counts.findings_total),
    '/app/decisions': Boolean(!pending && counts && counts.decisions_total > 0 && counts.open_decisions === 0),
    '/app/brief': Boolean(activeRequest?.latest_version_number && activeRequest.latest_version_number >= 1),
    '/app/compare': Boolean(counts && counts.scope_changes > 0 && !counts.pending_changes),
    '/app/versions': Boolean(activeRequest?.latest_version_number && activeRequest.latest_version_number >= 2),
  };

  const renderSidebarContent = (isMobile = false) => {
    const isNarrow = collapsed && !isMobile;

    return (
      <div className="h-full flex flex-col text-surface relative overflow-hidden">
        {/* Subtle Champagne ambient sheen */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-20 -right-16 w-52 h-52 rounded-full opacity-15 blur-3xl"
          style={{ background: '#D9BFA5' }}
        />

        {/* Brand Header */}
        <div
          className={`h-16 border-b border-teal-border/15 shrink-0 flex items-center relative z-10 ${
            isNarrow ? 'justify-center px-2' : 'justify-between px-4'
          }`}
        >
          {isNarrow ? (
            <Link
              to="/"
              title="ScopePilot"
              className="w-9 h-9 rounded-xl bg-[#FBF6F0] flex items-center justify-center shadow-sm hover:scale-105 transition-transform"
            >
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
              className="p-1.5 rounded-lg text-white/55 hover:text-teal-border hover:bg-white/10 transition-colors"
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
              className="w-9 h-9 rounded-xl flex items-center justify-center text-white/70 hover:text-teal-border hover:bg-white/10 transition-colors"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Custom Animated Project Picker */}
        {!isNarrow && (
          <div className="px-4 py-4 border-b border-teal-border/15 relative z-20">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[10px] font-mono uppercase tracking-[0.16em] text-teal-border/80 font-semibold">
                Active Project
              </span>
              {activeRequest && (
                <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/8 border border-teal-border/20 text-teal-border">
                  <span className="w-1.5 h-1.5 rounded-full bg-confirmed" />
                  {activeRequest.latest_version_number ? `v${activeRequest.latest_version_number}` : 'Draft'}
                </span>
              )}
            </div>

            <div className="relative">
              <button
                type="button"
                onClick={() => setPickerOpen((o) => !o)}
                className="w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl bg-white/[0.06] hover:bg-white/[0.11] border border-teal-border/20 text-left transition-all"
              >
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-surface truncate">
                    {activeRequest?.title || 'Select project'}
                  </div>
                  {activeRequest && (
                    <div className="text-[10px] font-mono text-white/55 truncate mt-0.5">
                      {activeRequest.counts.confirmed} confirmed · {activeRequest.counts.open_decisions} open
                    </div>
                  )}
                </div>
                <ChevronsUpDown className="w-3.5 h-3.5 text-teal-border/75 shrink-0" />
              </button>

              <AnimatePresence>
                {pickerOpen && (
                  <>
                    <div className="fixed inset-0 z-10" onClick={() => setPickerOpen(false)} />
                    <motion.div
                      initial={{ opacity: 0, y: -6, scale: 0.98 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: -6, scale: 0.98 }}
                      transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
                      className="sidebar-scroll absolute left-0 right-0 mt-2 rounded-xl bg-[#2A2226] border border-teal-border/25 shadow-elevated overflow-hidden z-20 max-h-60 overflow-y-auto"
                    >
                      {requests.map((r) => {
                        const selected = r.id === activeRequest?.id;
                        return (
                          <button
                            key={r.id}
                            type="button"
                            onClick={() => {
                              selectRequest(r.id);
                              setPickerOpen(false);
                            }}
                            className={`w-full text-left px-3 py-2.5 border-b border-white/5 last:border-0 transition-colors flex items-center justify-between gap-2 ${
                              selected ? 'bg-teal/40 text-surface' : 'hover:bg-white/5 text-white/80'
                            }`}
                          >
                            <div className="min-w-0">
                              <div className="text-xs font-semibold truncate">{r.title}</div>
                              <div className="text-[10px] font-mono text-white/55 mt-0.5">
                                {r.latest_version_number ? `v${r.latest_version_number}` : 'Draft'} · {r.counts.confirmed} confirmed
                              </div>
                            </div>
                            {selected && <Check className="w-3.5 h-3.5 text-teal-border shrink-0" />}
                          </button>
                        );
                      })}
                    </motion.div>
                  </>
                )}
              </AnimatePresence>
            </div>
          </div>
        )}

        {/* Grouped Navigation — Oxblood Glass Active Pill + Subtle Vertical Progress Line & Checkmarks */}
        <nav className="sidebar-scroll flex-1 px-3 py-4 flex flex-col gap-5 overflow-y-auto relative z-10" aria-label="Workspace navigation">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="flex flex-col gap-1">
              {!isNarrow && (
                <div className="px-3 mb-1.5 text-[10px] font-mono font-semibold uppercase tracking-[0.18em] text-teal-border/50">
                  {group.label}
                </div>
              )}

              <div className="relative flex flex-col gap-1">
                {/* Subtle vertical workflow connector line */}
                {!isNarrow && (
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute left-[23px] top-5 bottom-5 w-px bg-gradient-to-b from-teal-border/25 via-white/10 to-teal-border/20"
                  />
                )}

                {group.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname.startsWith(item.to);
                  const isDone = stageDone[item.to];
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
                      {/* Refined translucent Oxblood glass active pill + Champagne left indicator */}
                      {isActive && (
                        <motion.span
                          layoutId={isMobile ? 'mobileActivePill' : 'desktopActivePill'}
                          transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                          className="absolute inset-0 rounded-xl border border-teal-border/35 shadow-soft"
                          style={{
                            background: 'linear-gradient(110deg, rgba(135, 63, 76, 0.46) 0%, rgba(100, 43, 56, 0.28) 100%)',
                          }}
                        >
                          <span className="absolute left-0 top-2.5 bottom-2.5 w-[3px] rounded-r-full bg-teal-border" />
                        </motion.span>
                      )}

                      <motion.span
                        whileHover={{ x: isNarrow ? 0 : 2 }}
                        transition={{ duration: 0.14 }}
                        className={`relative z-10 flex items-center ${
                          isNarrow ? 'justify-center px-2 py-2.5' : 'gap-3 px-2.5 py-2.5'
                        } text-[13px] font-medium transition-colors ${
                          isActive ? 'text-teal-border font-semibold' : 'text-white/75 group-hover:text-surface'
                        }`}
                      >
                        {/* Icon node with subtle live completion indicator */}
                        <span
                          className={`relative w-7 h-7 rounded-lg flex items-center justify-center shrink-0 transition-colors border ${
                            isActive
                              ? 'bg-teal-border/15 border-teal-border/40 text-teal-border'
                              : isDone
                                ? 'bg-[#211B1F] border-confirmed/40 text-white/85 group-hover:border-confirmed/70'
                                : 'bg-[#211B1F] border-white/10 text-white/65 group-hover:border-white/25 group-hover:text-white'
                          }`}
                        >
                          <Icon className="w-3.5 h-3.5" />
                          {isDone && (
                            <span
                              title="Stage completed"
                              className="absolute -bottom-1 -right-1 w-3.5 h-3.5 rounded-full bg-confirmed border border-[#211B1F] flex items-center justify-center"
                            >
                              <Check className="w-2 h-2 text-surface stroke-[3]" />
                            </span>
                          )}
                        </span>

                        {!isNarrow && (
                          <span className="truncate flex-1">{item.label}</span>
                        )}

                        {!isNarrow && openCount > 0 ? (
                          <span className="ml-auto inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 text-[10px] font-bold rounded-full bg-unclear text-surface shadow-sm">
                            {openCount}
                          </span>
                        ) : !isNarrow ? (
                          <span className={`font-mono text-[10px] ${isActive ? 'text-teal-border/80' : 'text-white/30'}`}>
                            {item.step}
                          </span>
                        ) : null}

                        {isNarrow && openCount > 0 && (
                          <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-unclear ring-2 ring-navy-deep" />
                        )}
                      </motion.span>
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Bottom Demo Guide Toggle + User Card */}
        <div className="p-3 border-t border-teal-border/15 flex flex-col gap-2.5 shrink-0 relative z-10">
          {isDemoUser && !demoPanelOpen && !isNarrow && (
            <button
              type="button"
              onClick={() => setDemoPanelOpen(true)}
              className="w-full flex items-center justify-center gap-1.5 h-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] border border-teal-border/20 text-xs font-semibold text-teal-border transition-colors"
            >
              <Compass className="w-3.5 h-3.5" />
              <span>Show Demo Guide</span>
            </button>
          )}
          <div
            className={`rounded-xl bg-white/[0.05] border border-white/10 flex items-center ${
              isNarrow ? 'justify-center p-2' : 'gap-2.5 p-2.5'
            }`}
          >
            <span className="relative w-8 h-8 rounded-full bg-teal/50 border border-teal-border/40 flex items-center justify-center text-xs font-bold text-teal-border shrink-0">
              {(user?.name || 'D')[0].toUpperCase()}
              <span className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-confirmed border-2 border-navy-deep" />
            </span>
            {!isNarrow && (
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate text-surface">{user?.name || 'Demo Reviewer'}</div>
                <div className="text-[10px] text-white/55 truncate">{user?.email || 'demo@scopepilot.app'}</div>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="sp-space min-h-screen flex bg-canvas" data-dark={dark}>
      {/* Desktop Animated Collapsible Sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 78 : 272 }}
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
            {isDemoUser || !user ? <Link to="/login" className="text-xs font-semibold text-teal-dark">Sign in</Link>
              : <button onClick={logout} className="text-xs font-semibold text-navy">Sign out</button>}
            <button className="w-9 h-9 rounded-lg border border-line text-navy grid place-items-center hover:bg-canvas"
              aria-label={dark ? 'Use light mode' : 'Use dark mode'} onClick={() => {
                localStorage.setItem('scopepilot_theme', dark ? 'light' : 'dark');
                setDark(!dark);
              }}>{dark ? <Sun size={16}/> : <Moon size={16}/>}</button>
            {/* Functional filter search */}
            {currentNav?.to === '/app/evidence' && <div className="relative hidden md:block">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter findings & items..."
                aria-label="Filter findings and items"
                className="h-9 w-52 pl-8 pr-3 rounded-lg border border-line bg-canvas text-xs text-navy placeholder:text-muted focus:bg-white focus:border-teal transition-colors"
              />
            </div>}

            {/* Real audit notifications popover */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="Recent audit notifications"
                className="relative w-9 h-9 rounded-lg border border-line bg-surface hover:bg-canvas flex items-center justify-center text-navy transition-colors"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-teal" />
                )}
              </button>

              {notifOpen && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setNotifOpen(false)} />
                  <div className="absolute right-0 mt-2 w-80 bg-surface border border-line rounded-xl shadow-elevated z-20 overflow-hidden">
                    <div className="px-4 py-2.5 border-b border-line flex items-center justify-between">
                      <span className="text-xs font-semibold text-navy">Notification Center</span>
                      <Link
                        to="/app/versions"
                        onClick={() => setNotifOpen(false)}
                        className="text-[11px] font-semibold text-teal-dark hover:underline"
                      >
                        Full history
                      </Link>
                    </div>
                    <div className="p-3 border-b border-line space-y-2">
                      <div className="flex justify-between text-xs">
                        <span>{unreadCount} unread events</span>
                        <button onClick={markAllRead} className="text-teal-dark font-semibold">
                          Mark all read
                        </button>
                      </div>
                      <div className="rounded-lg bg-canvas p-3 text-xs">
                        <div className="font-semibold text-navy">Needs attention</div>
                        <Link to="/app/decisions" onClick={() => setNotifOpen(false)}
                          className="block mt-1 text-teal-dark">
                          {counts?.open_decisions ?? 0} open decisions
                        </Link>
                        <div className="mt-2 text-ink-muted">
                          Severity: not assessed
                        </div>
                        <div className="text-ink-muted">
                          Confidence: not available
                        </div>
                      </div>
                      <button onClick={() => setShowActivity(v => !v)}
                        className="text-xs font-semibold text-teal-dark">
                        {showActivity ? 'Hide routine activity' : 'Show routine activity'}
                        {' '}({groupedEvents.length})
                      </button>
                    </div>
                    <div className="max-h-72 overflow-y-auto divide-y divide-line">
                      {showActivity && groupedEvents.slice(0, 20).map(({ event: ev, count }) => (
                        <div key={ev.id} className="px-4 py-2.5">
                          <div className="text-xs text-navy font-medium leading-snug">{ev.summary}{count > 1 && <span className="ml-2 text-teal-dark">×{count}</span>}</div>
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
          {activeRequest && ['/app/evidence','/app/decisions','/app/brief','/app/compare'].includes(location.pathname) &&
            <Progress project={activeRequest} current={location.pathname}/>}
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
          >
            {pending && activeRequest && (
              <DecisionProgress key={pending} project={activeRequest.id} job={pending} showReviewLink={needsDecisions} />
            )}
            {!(pending && needsDecisions) && children}
          </motion.div>
          {isDemoUser && currentNav?.to === '/app/new' && <GuidedDemoPanel />}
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

      {/* Judge Demo Guide (demo sessions only) */}
      {isDemoUser && currentNav?.to !== '/app/new' && <GuidedDemoPanel />}
    </div>
  );
}
