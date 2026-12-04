import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { KeyRound, ShieldCheck, UserPlus, Users, Wrench } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';

interface DemoAccount {
  role: string;
  label: string;
  email: string;
  password: string;
}

export const AuthPage: React.FC = () => {
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [ward, setWard] = useState('Koramangala');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);

  useEffect(() => {
    apiRequest<{ accounts: DemoAccount[] }>('/api/auth/demo-accounts')
      .then((res) => setDemoAccounts(res.accounts))
      .catch(() => {});
  }, []);

  const redirectByRole = (role: string) => {
    if (role === 'admin') navigate('/admin');
    else if (role === 'worker') navigate('/worker');
    else navigate('/citizen');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        const u = await login(email, password);
        redirectByRole(u.role);
      } else {
        const u = await register({ email, password, full_name: fullName, phone, ward });
        redirectByRole(u.role);
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickDemo = async (acc: DemoAccount) => {
    setError(null);
    setSubmitting(true);
    try {
      const u = await login(acc.email, acc.password);
      redirectByRole(u.role);
    } catch (err: any) {
      setError(err.message || 'Demo login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-sand-ivory py-12 px-4 sm:px-6">
      <div className="max-w-5xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Form Card */}
        <div className="lg:col-span-6 bg-white rounded-3xl p-6 sm:p-8 border border-sand-base/60 shadow-civic">
          <div className="flex rounded-2xl bg-sand-warm p-1 mb-6">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`flex-1 py-2.5 rounded-xl text-sm font-semibold transition inline-flex items-center justify-center gap-1.5 ${
                mode === 'login' ? 'bg-teal-deep text-sand-ivory shadow-sm' : 'text-civic-muted'
              }`}
            >
              <KeyRound className="w-4 h-4" /> Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`flex-1 py-2.5 rounded-xl text-sm font-semibold transition inline-flex items-center justify-center gap-1.5 ${
                mode === 'register' ? 'bg-teal-deep text-sand-ivory shadow-sm' : 'text-civic-muted'
              }`}
            >
              <UserPlus className="w-4 h-4" /> Citizen Register
            </button>
          </div>

          <h1 className="font-display text-3xl text-teal-deep">
            {mode === 'login' ? 'Access CivicResolve AI' : 'Create Citizen Account'}
          </h1>
          <p className="text-xs text-civic-muted mt-1 mb-6">
            {mode === 'login'
              ? 'Role-based access routes automatically to Citizen, Admin, or Field Worker dashboards.'
              : 'Register to submit geotagged civic reports, track repairs, and verify completions.'}
          </p>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-civic-terracotta/15 border border-civic-terracotta text-civic-terracottaDark text-xs font-medium">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-civic-text mb-1">Full Name</label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Kavya Murthy"
                    className="w-full rounded-xl border border-sand-base px-3.5 py-2.5 text-sm bg-sand-ivory/40 focus:outline-none focus:border-teal-primary"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-civic-text mb-1">Phone</label>
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="+91-98..."
                      className="w-full rounded-xl border border-sand-base px-3.5 py-2.5 text-sm bg-sand-ivory/40 focus:outline-none focus:border-teal-primary"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-civic-text mb-1">Bengaluru Ward</label>
                    <input
                      value={ward}
                      onChange={(e) => setWard(e.target.value)}
                      className="w-full rounded-xl border border-sand-base px-3.5 py-2.5 text-sm bg-sand-ivory/40 focus:outline-none focus:border-teal-primary"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-semibold text-civic-text mb-1">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@civicresolve.in"
                className="w-full rounded-xl border border-sand-base px-3.5 py-2.5 text-sm bg-sand-ivory/40 focus:outline-none focus:border-teal-primary"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-civic-text mb-1">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-sand-base px-3.5 py-2.5 text-sm bg-sand-ivory/40 focus:outline-none focus:border-teal-primary"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-3 rounded-xl bg-teal-deep text-sand-ivory font-semibold text-sm hover:bg-teal-primary transition disabled:opacity-60"
            >
              {submitting
                ? 'Authenticating...'
                : mode === 'login'
                ? 'Sign In to Dashboard'
                : 'Create Citizen Account'}
            </button>
          </form>
        </div>

        {/* Demo Accounts Card */}
        <div className="lg:col-span-6 bg-sand-light/60 rounded-3xl p-6 sm:p-8 border border-sand-base space-y-4">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-teal-primary">
              Hackathon Evaluation Access
            </span>
            <h2 className="font-display text-2xl text-teal-deep mt-0.5">
              One-Click Role-Based Demo Sign-In
            </h2>
            <p className="text-xs text-civic-muted mt-1">
              Test strict role-based dashboards with pre-seeded Bengaluru incidents, duplicate
              clusters, and active work orders.
            </p>
          </div>

          <div className="space-y-2.5">
            {demoAccounts.map((acc) => (
              <button
                key={acc.email}
                type="button"
                disabled={submitting}
                onClick={() => handleQuickDemo(acc)}
                className="w-full text-left p-3.5 rounded-2xl bg-white border border-sand-base/80 hover:border-teal-primary hover:shadow-card transition flex items-center justify-between gap-3"
              >
                <div className="flex items-center gap-3">
                  <div
                    className={`w-9 h-9 rounded-xl flex items-center justify-center ${
                      acc.role === 'admin'
                        ? 'bg-teal-deep text-sand-ivory'
                        : acc.role === 'worker'
                        ? 'bg-sand-dark text-white'
                        : 'bg-teal-mist text-teal-deep'
                    }`}
                  >
                    {acc.role === 'admin' ? (
                      <ShieldCheck className="w-4 h-4" />
                    ) : acc.role === 'worker' ? (
                      <Wrench className="w-4 h-4" />
                    ) : (
                      <Users className="w-4 h-4" />
                    )}
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-teal-deep">{acc.label}</div>
                    <div className="text-[11px] font-mono text-civic-muted">{acc.email}</div>
                  </div>
                </div>
                <span className="text-xs font-semibold px-3 py-1 rounded-lg bg-sand-ivory text-teal-deep border border-sand-base">
                  Enter →
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
