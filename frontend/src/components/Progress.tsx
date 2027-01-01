import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';
import type { RequestSummary } from '../types/api';

export function steps(project: RequestSummary) {
  const c = project.counts;
  return [
    {path:'evidence', label:'Requirements', action:'Review requirements', done:c.findings_total > 0 && c.reviewed === c.findings_total},
    {path:'decisions', label:'Questions', action:'Review questions', done:!project.decision_job_id && c.open_decisions === 0 && c.decisions_total > 0},
    {path:'brief', label:'Brief', action:'Review the brief', done:!!project.latest_version_number},
    {path:'compare', label:'Changes', action:'Compare follow-up', done:c.scope_changes > 0 && !c.pending_changes},
  ];
}

export function nextStep(project: RequestSummary) {
  const stages = steps(project);
  if (project.counts.pending_changes) return {...stages[3], action:'Review scope changes'};
  if (!stages[0].done) return stages[0];
  if (project.decision_job_id || project.counts.open_decisions) return stages[1];
  return stages[2].done ? stages[3] : stages[2];
}

export function Progress({project, current}: {project:RequestSummary;current:string}) {
  return <nav className="sp-progress no-print" aria-label="Project stages">
    {steps(project).map((step, i) => <Link key={step.path} to={'/app/'+step.path}
        aria-current={current === '/app/'+step.path ? 'step' : undefined}>
      <span className={step.done ? 'done' : ''}>{step.done ? <Check size={14} aria-label="Completed"/> : i+1}</span>
      {step.label}
    </Link>)}
  </nav>;
}
