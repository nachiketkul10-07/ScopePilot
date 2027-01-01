import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { api } from '../lib/api';
import { useWorkspace } from '../context/WorkspaceContext';

const stages: Record<string, string> = {
  cdd_proposing: 'Preparing questions from your findings…',
  cdd_critiquing: 'Checking the questions and their sources…',
  updating_evidence: 'Updating questions to match your edits…',
  cdd_ranking: 'Linking questions to work items…',
};

export function DecisionProgress({ project, job, showReviewLink }: {
  project: string; job: string; showReviewLink: boolean;
}) {
  const { refreshProject } = useWorkspace();
  const [message, setMessage] = useState(stages.cdd_proposing);
  const [failed, setFailed] = useState(false);
  const [run, setRun] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: number;
    let delay = 1500;
    const poll = async () => {
      try {
        const result = await api.decisionProgress(project, job);
        if (stopped) return;
        if (result.status === 'succeeded') {
          setMessage('Opening your project questions…');
          await refreshProject(project);
        } else if (result.status === 'failed' || Date.now() - Date.parse(result.updated_at) > 120000) {
          setMessage('The questions could not be completed. Your findings are saved.');
          setFailed(true);
          return;
        } else {
          setMessage(stages[result.stage] ?? 'Preparing questions…');
        }
        delay = Math.min(4000, delay + 500);
      } catch {
        if (stopped) return;
        setMessage('Unable to check progress. Reconnecting…');
        delay = Math.min(15000, delay * 2);
      }
      if (!stopped) timer = window.setTimeout(poll, delay);
    };
    timer = window.setTimeout(poll, delay);
    return () => { stopped = true; clearTimeout(timer); };
  }, [project, job, refreshProject, run]);

  const retry = async () => {
    setFailed(false);
    setMessage('Checking the latest evidence…');
    try {
      await api.retryQuestions(project);
    } catch {
      // A different tab may already have restarted or completed the same job.
      setMessage('Checking whether questions are ready…');
    }
    setRun(n => n + 1);
  };

  return (
    <div role="status" className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 text-sm text-navy">
      {!failed && <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />}
      <span>{message}</span>
      {failed && <button type="button" className="font-semibold underline" onClick={retry}>Retry questions</button>}
      {showReviewLink && <Link to="/app/evidence" className="ml-auto font-semibold underline">Review evidence</Link>}
    </div>
  );
}
