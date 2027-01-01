import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, FilePlus2, Loader2, RotateCcw, Trash2, Archive, ArchiveRestore,
  Search, ListChecks, CircleHelp, Layers, GitCompare, ChevronRight } from 'lucide-react';
import { nextStep, Progress } from '../components/Progress';
import { api } from '../lib/api';
import type { AlignmentSession, Finding, RequestSummary } from '../types/api';
import { SkeletonOverview } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';
import { computeReadinessReport } from '../features/readiness/readinessMetrics';
import { ScopeReadinessWidget } from '../features/readiness/ScopeReadinessWidget';

export function OverviewPage() {
  const { activeRequest, requests, loading, error, selectRequest, refreshWorkspace, resetDemoProject, pushToast } = useWorkspace();
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('new');
  const [archived, setArchived] = useState(false);
  const [hidden, setHidden] = useState<string[]>(() => JSON.parse(localStorage.getItem('scopepilot_archived') || '[]'));
  const toggleArchive = (id:string) => {
    const next = hidden.includes(id) ? hidden.filter(item => item !== id) : [...hidden, id];
    setHidden(next);
    localStorage.setItem('scopepilot_archived', JSON.stringify(next));
    pushToast('success', archived ? 'Restored to this browser’s project list.' : 'Archived in this browser. Find it under Archived.');
  };
  const [deleteTarget, setDeleteTarget] = useState<RequestSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [readinessFindings, setReadinessFindings] = useState<Finding[] | null>(null);
  const [readinessAlignment, setReadinessAlignment] = useState<AlignmentSession | null>(null);

  useEffect(() => {
    if (!activeRequest || !reportOpen) {
      setReadinessFindings(null);
      setReadinessAlignment(null);
      return;
    }
    setReadinessFindings(null);
    setReadinessAlignment(null);
    let cancelled = false;
    Promise.all([
      api.listFindings(activeRequest.id).catch(() => null),
      api.getAlignment(activeRequest.id).then((res) => res.session).catch(() => null),
    ]).then(([f, a]) => {
      if (cancelled) return;
      setReadinessFindings(f);
      setReadinessAlignment(a);
    });
    return () => {
      cancelled = true;
    };
  }, [reportOpen, activeRequest?.id, activeRequest?.counts.findings_total, activeRequest?.counts.open_decisions]);

  const readinessReport = useMemo(
    () => (activeRequest ? computeReadinessReport(activeRequest, readinessFindings, readinessAlignment) : null),
    [activeRequest, readinessFindings, readinessAlignment],
  );

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.deleteRequest(deleteTarget.id);
      const deletedTitle = deleteTarget.title;
      setDeleteTarget(null);
      await refreshWorkspace();
      pushToast('success', `Deleted "${deletedTitle}".`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to delete project.');
    } finally {
      setDeleting(false);
    }
  };

  if (loading && !activeRequest) {
    return <SkeletonOverview />;
  }

  if (error) {
    return (
      <div className="bg-missing-bg border border-missing-border rounded-xl p-6 text-missing-text">
        <div className="font-semibold text-sm">Could not load workspace</div>
        <p className="text-xs mt-1">{error}</p>
      </div>
    );
  }

  if (!activeRequest) {
    return (
      <div className="bg-surface border border-line rounded-2xl p-10 text-center max-w-lg mx-auto">
        <FilePlus2 className="w-8 h-8 text-teal mx-auto mb-3" />
        <h2 className="text-lg font-semibold text-navy">No projects yet</h2>
        <p className="text-sm text-ink-muted mt-1 mb-5">Paste a client conversation to extract evidence-backed requirements.</p>
        <Link
          to="/app/new"
          className="btn-primary-gradient inline-flex items-center gap-2 h-10 px-5 rounded-lg text-white text-sm font-semibold"
        >
          <span>Analyse a Client Request</span>
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    );
  }

  const c = activeRequest.counts;
  const next = nextStep(activeRequest);
  const rows = requests.filter(r => hidden.includes(r.id) === archived &&
    (r.title+' '+r.client_name).toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a,b) => sort === 'name' ? a.title.localeCompare(b.title) : sort === 'open' ?
        b.counts.open_decisions - a.counts.open_decisions : Date.parse(b.created_at)-Date.parse(a.created_at));
  const metrics = [
    {icon:ListChecks, label:'Findings reviewed', count:(c.reviewed ?? 0)+' / '+c.findings_total, page:'evidence'},
    {icon:CircleHelp, label:'Open questions', count:c.open_decisions, page:'decisions?view=open'},
    {icon:Layers, label:'Ready to start', count:c.safe_deliverables, page:'decisions?view=work'},
    {icon:GitCompare, label:'Pending changes', count:c.pending_changes, page:'compare'},
  ];
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center justify-between gap-3">
        <h1 className="font-bold text-2xl text-navy tracking-tight">Project overview</h1>
        <Link className="btn-primary-gradient inline-flex items-center gap-2 rounded-xl text-white text-sm font-semibold py-3 px-4" to="/app/new">
          <FilePlus2 size={17}/>New analysis
        </Link>
      </div>
      <section className="sp-focus">
        <svg viewBox="0 0 380 240" aria-hidden="true">
          {[48,76,102,132,160].map(r => <circle key={r} cx="235" cy="122" r={r} fill="none" stroke="#ffd2aa" opacity=".22"/>)}
          <circle cx="235" cy="122" r="90" strokeDasharray="1 7" fill="none" strokeWidth="7" stroke="#ffd2aa" opacity=".62"/>
          <path d="M0 201Q65 78 114 139T235 122" fill="none" strokeWidth="2" stroke="#ffd2aa" strokeDasharray="4 6"/>
          <g transform="rotate(32 235 122)">
            <path d="M235 45L258 146L235 131L212 146Z" fill="#ffe4c8"/>
            <path d="M235 45V131L258 146Z" fill="#e2a986"/>
            <path d="M235 195L250 149L235 140L220 149Z" fill="#ffe4c8" opacity=".55"/>
          </g>
        </svg>
        <div className="relative sm:w-2/3">
          <p className="text-xs uppercase font-semibold tracking-widest opacity-80">{activeRequest.is_demo ? 'Sample project' : 'Current project'} · {activeRequest.client_name}</p>
          <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight my-3 break-words">{activeRequest.title}</h2>
          <p className="text-sm opacity-90">{c.blocked_deliverables ? c.blocked_deliverables+' work items on hold. Check which answers are needed.' :
              activeRequest.latest_version_number ? 'Approved brief · Version '+activeRequest.latest_version_number : 'Review the details with your client before approving the brief.'}</p>
          <Link to={'/app/'+next.path} className="inline-flex items-center gap-3 mt-6 px-4 py-2.5 text-sm font-semibold rounded-lg">{next.action}<ArrowRight size={16}/></Link>
        </div>
      </section>
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        {metrics.map(({icon:Icon, label, count, page}) => <Link key={label} to={'/app/'+page}
          className="sp-stat bg-surface border border-line rounded-2xl p-4 flex gap-3 items-center">
          <span><Icon size={19}/></span><div><p className="text-xl font-bold text-navy">{count}</p>
          <p className="text-xs text-ink-muted">{label}</p></div>
        </Link>)}
      </div>
      <div className="bg-surface border border-line rounded-2xl overflow-hidden">
        <div className="flex items-center justify-between flex-wrap gap-3 p-5">
          <div className="flex items-center gap-4">
            <h2 className="font-bold text-navy">Projects</h2>
            {['Active','Archived'].map((label,i) => <button key={label} onClick={() => setArchived(i===1)}
              aria-pressed={archived === (i===1)} className="sp-tab">{label}</button>)}
          </div>
          <div className="flex flex-wrap gap-2 items-center text-xs text-navy">
            <label className="relative"><Search size={14} className="absolute left-3 top-3 text-muted"/>
              <input type="search" className="border border-line bg-canvas pl-9 pr-2 rounded-lg h-9 w-44" placeholder="Search projects" aria-label="Search projects" value={query} onChange={e => setQuery(e.target.value)}/>
            </label>
            <select aria-label="Sort projects" className="bg-surface px-2 h-9 rounded-lg border border-line" value={sort} onChange={e => setSort(e.target.value)}>
              <option value="new">Newest first</option><option value="name">A to Z</option><option value="open">Most questions</option>
            </select>
          </div>
        </div>
        {!rows.length && <p className="p-6 text-sm text-ink-muted border-t border-line">{query ? 'No matching projects.' : archived ? 'No archived projects on this browser.' : 'No active projects in this list.'}</p>}
        {rows.map(r => <div key={r.id} className="sp-row flex items-center gap-3 px-5 py-4 border-t border-line">
          <button type="button" className="text-left flex-1 min-w-0" onClick={() => selectRequest(r.id)} aria-pressed={activeRequest.id===r.id}>
            <div className="text-sm truncate font-semibold text-navy">{r.title}</div>
            <p className="text-xs mt-1 text-ink-muted truncate">{r.client_name} · {new Date(r.created_at).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})}</p>
          </button>
          <div className="hidden md:block w-36 text-xs text-ink-muted">
            {r.counts.reviewed ?? 0} of {r.counts.findings_total} reviewed
            <progress className="mt-1 block w-full" max={r.counts.findings_total || 1} value={r.counts.reviewed ?? 0}/>
          </div>
          <button className="text-ink-muted p-1" title={archived ? 'Restore in this browser' : 'Archive in this browser'} onClick={() => toggleArchive(r.id)}>
            {archived ? <ArchiveRestore size={16}/> : <Archive size={16}/>}
          </button>
          {r.is_demo ? <button className="text-ink-muted p-1" title="Reset sample project" onClick={resetDemoProject}><RotateCcw size={16}/></button>
            : <button title="Delete project" className="text-ink-muted p-1" onClick={() => setDeleteTarget(r)}><Trash2 size={16}/></button>}
          <Link className="text-teal-dark inline-flex items-center gap-1 font-semibold text-xs" to={'/app/'+nextStep(r).path} onClick={() => selectRequest(r.id)}>Open <ChevronRight size={15}/></Link>
        </div>)}
      </div>
      {readinessReport && <details onToggle={e => setReportOpen(e.currentTarget.open)} className="bg-surface border border-line rounded-xl p-4">
        <summary className="text-sm text-navy font-semibold cursor-pointer">Readiness report for the current project</summary>
        <div className="mt-4"><Progress project={activeRequest} current=""/><ScopeReadinessWidget report={readinessReport}/></div>
      </details>}

      {/* Confirm Delete Project Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 bg-navy/50 flex items-center justify-center p-4">
          <div className="bg-surface border border-line rounded-2xl max-w-md w-full p-6 shadow-elevated flex flex-col gap-4">
            <div className="flex items-center gap-2.5">
              <span className="w-9 h-9 rounded-lg bg-missing-bg text-missing-text flex items-center justify-center shrink-0">
                <Trash2 className="w-4 h-4" />
              </span>
              <div>
                <h3 className="text-base font-bold text-navy">Delete Request?</h3>
                <p className="text-xs text-ink-muted">This permanently removes the request and its derived data.</p>
              </div>
            </div>
            <div className="rounded-xl bg-canvas border border-line p-3 text-xs font-semibold text-navy">
              {deleteTarget.title}
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="h-9 px-4 rounded-lg border border-line text-xs font-semibold text-navy hover:bg-canvas"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={handleConfirmDelete}
                className="inline-flex items-center gap-1.5 h-9 px-4 rounded-lg bg-missing text-surface text-xs font-semibold hover:opacity-90 disabled:opacity-60"
              >
                {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Delete Permanently</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
