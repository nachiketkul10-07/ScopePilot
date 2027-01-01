import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Compass, Eye, EyeOff, MailCheck } from 'lucide-react';
import { api, setStoredToken } from '../lib/api';

export function AuthPage({ register = false }: { register?: boolean }) {
  const navigate = useNavigate();
  const [settings, setSettings] = useState<{enabled:boolean;preview:boolean}>();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [reset, setReset] = useState(false);
  const [sent, setSent] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.emailSettings().then(setSettings).catch(() => setError('Could not load email settings. Refresh to retry.'));
  }, []);
  useEffect(() => {
    if (!seconds) return;
    const id = setTimeout(() => setSeconds(seconds - 1), 1000);
    return () => clearTimeout(id);
  }, [seconds]);

  function restart(recover = false) {
    setSent(false); setCode(''); setPassword(''); setReset(recover); setShow(false);
    setError(''); setNotice('');
  }
  const needsCode = settings?.enabled && (register || reset);
  async function submit(resend = false) {
    setBusy(true);
    setError('');
    try {
      if (needsCode && (!sent || resend)) {
        await api.emailCode(email, reset ? 'reset' : 'register');
        setSent(true); setCode(''); setShow(false); setSeconds(60);
        return;
      }
      if (reset) {
        await api.resetPassword(email, code, password);
        restart();
        setNotice('Password changed. Sign in with your new password.');
        return;
      }
      const res = register ? await api.register({name:name.trim(), email, password, code})
        : await api.login({email, password});
      setStoredToken(res.access_token);
      localStorage.setItem('scopepilot_user', JSON.stringify(res.user));
      localStorage.removeItem('scopepilot_active_request');
      navigate('/app/overview', {replace:true});
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Please try again.');
    } finally { setBusy(false); }
  }
  const input = 'block w-full mt-1.5 px-3 py-3 rounded-xl border border-line bg-white text-navy';
  return (
    <main className="min-h-screen bg-canvas flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-4xl grid md:grid-cols-2 rounded-3xl overflow-hidden border border-line shadow-elevated bg-surface">
        <aside className="sidebar-gradient text-white p-7 sm:p-10 flex flex-col justify-between gap-12">
          <Link to="/" className="flex items-center gap-2 text-xl font-bold"><Compass/> ScopePilot</Link>
          <div className="hidden md:block">
            <div className="relative h-36 mb-8" aria-hidden="true">
              {[0,1,2].map(i => <div key={i} className="absolute rounded-xl border border-white/30 bg-white/10 p-5 w-44 h-24"
                style={{top:i*22,left:i*40,transform:'rotate(-10deg)',backdropFilter:'blur(8px)'}}>
                <div className="w-6 h-2 bg-white/70 rounded mb-3"/><div className="h-1 bg-white/40 rounded mb-2"/><div className="w-20 h-1 bg-white/40 rounded"/>
              </div>)}
            </div>
            <p className="text-3xl font-semibold leading-tight">Turn client requests into a clear plan.</p>
            <p className="text-sm opacity-80 mt-4">Review requirements, resolve questions and agree on the brief in one workspace.</p>
          </div>
          <Link to="/app/overview" className="hidden md:flex items-center gap-2 text-sm">Open workspace <ArrowRight size={16}/></Link>
        </aside>
        <section className="p-6 sm:p-10 self-center">
          {sent && <MailCheck className="text-teal mb-4"/>}
          <h1 className="text-2xl font-bold text-navy">{sent ? 'Check your email' : reset ? 'Reset password' : register ? 'Create your account' : 'Welcome back'}</h1>
          <p className="text-sm text-ink-muted mt-2 mb-6 break-words">
            {sent ? (reset ? 'If an account exists, use the code for ' : 'Enter the six-digit code for ') + email + '. It expires in 10 minutes.'
              : reset ? 'Enter your account email to get a reset code.' : register ? 'Keep your client projects together.' : 'Sign in to continue your projects.'}
          </p>
          {needsCode && settings?.preview && <p className="text-xs rounded-lg p-3 mb-4 bg-unclear-bg text-unclear-text">Local preview · Codes go to the private test folder on this computer. No email is sent.</p>}
          <form className="space-y-4 text-sm font-medium" onSubmit={event => {event.preventDefault(); void submit();}}>
            {!sent && register && <label className="block">Full name<input className={input} required autoComplete="name" maxLength={120} value={name} onChange={e => setName(e.target.value)}/></label>}
            {!sent && <label className="block">Email address<input className={input} type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)}/></label>}
            {sent && <label className="block">Verification code<input autoFocus required inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code" className={input+' tracking-[.45em] text-center text-xl'} maxLength={6} value={code} onChange={e => setCode(e.target.value)}/></label>}
            {(!reset && !sent || reset && sent) && <div>
              <label htmlFor="password">{reset ? 'New password' : 'Password'}</label>
              <div className="relative">
                <input id="password" className={input+' pr-12'} required type={show ? 'text' : 'password'} minLength={register || reset ? 12 : 1} maxLength={128}
                  autoComplete={register || reset ? 'new-password' : 'current-password'} value={password} onChange={e => setPassword(e.target.value)}/>
                <button type="button" className="absolute right-3 top-3" aria-label={show ? 'Hide password' : 'Show password'} onClick={() => setShow(!show)}>{show ? <EyeOff size={18}/> : <Eye size={18}/>}</button>
              </div>
              {register || reset ? <p className="mt-2 text-xs text-ink-muted">Use at least 12 characters.</p> : settings?.enabled && <button className="mt-3 text-teal-dark" type="button" onClick={() => restart(true)}>Forgot password?</button>}
            </div>}
            {error && <p role="alert" className="text-missing-text">{error}</p>}
            {notice && <p role="status" className="text-confirmed-text">{notice}</p>}
            <button disabled={busy || (register && !settings)} className="btn-primary-gradient w-full p-3 rounded-xl font-semibold text-white disabled:opacity-50">
              {busy ? 'Please wait…' : needsCode && !sent ? 'Send verification code' : reset ? 'Update password' : register ? sent ? 'Verify and create account' : 'Create account' : 'Sign in'}
            </button>
            {sent && <div className="flex justify-between text-xs text-teal-dark">
              <button type="button" disabled={busy} onClick={() => restart(reset)}>Change email</button>
              <button type="button" disabled={busy || seconds > 0} onClick={() => submit(true)}>{seconds ? 'Resend in '+seconds+'s' : 'Resend code'}</button>
            </div>}
          </form>
          <div className="mt-6 text-center text-sm text-teal-dark font-semibold">
            {reset ? <button disabled={busy} onClick={() => restart()}>Back to sign in</button> :
            <Link to={register ? '/login' : '/register'}>{register ? 'Already registered? Sign in' : 'New here? Create an account'}</Link>}
            <Link to="/app/overview" className="block md:hidden mt-4">Open workspace</Link>
          </div>
        </section>
      </div>
    </main>
  );
}
