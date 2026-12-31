import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, setStoredToken } from '../lib/api';

export function AuthPage({ register = false }: { register?: boolean }) {
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-surface border border-line rounded-2xl shadow-elevated p-8">
        <Link to="/" className="text-sm font-semibold text-teal-dark">ScopePilot</Link>
        <h1 className="text-3xl font-bold text-navy mt-5 mb-2">
          {register ? 'Create account' : 'Welcome back'}
        </h1>
        <p className="text-sm text-ink-muted mb-6">
          Manage your project requirements with confidence.
        </p>
        <form className="space-y-4" onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError('');
          try {
            const res = register
              ? await api.register({ name: name.trim(), email, password })
              : await api.login({ email, password });
            setStoredToken(res.access_token);
            localStorage.setItem('scopepilot_user', JSON.stringify(res.user));
            localStorage.removeItem('scopepilot_active_request');
            navigate('/app/overview', { replace: true });
          } catch (err) {
            setError(err instanceof Error ? err.message : 'Authentication failed.');
          } finally {
            setBusy(false);
          }
        }}>
          {register && (
            <label className="block text-sm font-medium">
              Full name
              <input required maxLength={120} value={name}
                onChange={e => setName(e.target.value)}
                className="block w-full mt-1 p-3 rounded-lg border border-line bg-canvas" />
            </label>
          )}
          <label className="block text-sm font-medium">
            Email
            <input required type="email" autoComplete="email" value={email}
              onChange={e => setEmail(e.target.value)}
              className="block w-full mt-1 p-3 rounded-lg border border-line bg-canvas" />
          </label>
          <label className="block text-sm font-medium">
            Password
            <input required type="password" minLength={register ? 12 : 1}
              maxLength={128}
              autoComplete={register ? 'new-password' : 'current-password'}
              value={password} onChange={e => setPassword(e.target.value)}
              className="block w-full mt-1 p-3 rounded-lg border border-line bg-canvas" />
          </label>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <button disabled={busy}
            className="w-full p-3 rounded-lg bg-navy text-white font-semibold disabled:opacity-50">
            {busy ? 'Please wait...' : register ? 'Create account' : 'Sign in'}
          </button>
        </form>
        <div className="mt-5 text-sm text-center">
          <Link className="text-teal-dark font-semibold" to={register ? '/login' : '/register'}>
            {register ? 'Already registered? Sign in' : 'New here? Create an account'}
          </Link>
        </div>
        <Link to="/app/overview" className="block mt-4 text-center text-sm text-ink-muted">
          Continue to workspace / demo
        </Link>
      </div>
    </div>
  );
}
