import React, { useState } from 'react';
import { IconShieldCheck, IconBuildingBank, IconLock } from '@tabler/icons-react';
import { api, AuthUser } from '../../services/api';
import { Language, TRANSLATIONS } from '../../i18n/translations';

interface AuthViewProps {
  language: Language;
  onLanguageChange: (lang: Language) => void;
  onAuthenticated: (user: AuthUser) => void;
}

export const AuthView: React.FC<AuthViewProps> = ({
  language,
  onLanguageChange,
  onAuthenticated,
}) => {
  const t = TRANSLATIONS[language];
  const isDemoEnabled = import.meta.env.DEV || import.meta.env.VITE_ENABLE_DEMO_LOGIN === 'true';
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await api.login(email, password)
          : await api.register({ email, full_name: fullName, password, preferred_language: language });
      api.setToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err: any) {
      setError(err.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = (demoEmail: string) => {
    setMode('login');
    setEmail(demoEmail);
    setPassword('CredNexus@2026');
    setError(null);
  };

  return (
    <div className="min-h-screen bg-slate-100 grid grid-cols-1 lg:grid-cols-12">
      {/* Left Enterprise Brand Panel */}
      <div
        className="hidden lg:flex lg:col-span-5 relative flex-col justify-between p-10 text-white bg-slate-950 bg-cover bg-center"
        style={{ backgroundImage: "linear-gradient(160deg, rgba(15,23,42,0.88), rgba(15,23,42,0.72)), url('/assets/hero-spiral.jpg')" }}
      >
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-md bg-white/10 border border-white/20 flex items-center justify-center">
            <IconBuildingBank className="h-5 w-5 text-white" stroke={1.75} />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight">{t.appTitle}</div>
            <div className="text-xs text-slate-300">Virtusa Jatayu Season 6 · Team Jatayu Deploy</div>
          </div>
        </div>

        <div className="space-y-4 max-w-md">
          <h2 className="text-2xl font-semibold leading-snug">
            Closed-Loop MSME Underwriting That Closes the Evidence Gap
          </h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Multi-agent investigation across Bank Statements, GST, ITR, KYC, and Bureau data with
            deterministic financial math, 33-rule policy enforcement, and mandatory human approval.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-300">
          <IconShieldCheck className="h-4 w-4 text-emerald-400 shrink-0" stroke={1.75} />
          <span>{t.humanGateNote}</span>
        </div>
      </div>

      {/* Right Authentication Form */}
      <div className="lg:col-span-7 bg-white flex flex-col justify-between py-8 px-6 sm:px-12 lg:px-16">
        {/* Top bar: brand + language */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-slate-900">
            <div className="h-7 w-7 rounded-md bg-slate-900 text-white flex items-center justify-center">
              <IconBuildingBank className="h-4 w-4" stroke={1.75} />
            </div>
            <span className="text-sm font-semibold tracking-tight">{t.appTitle}</span>
          </div>
          <select
            aria-label="Select language"
            value={language}
            onChange={(e) => onLanguageChange(e.target.value as Language)}
            className="text-xs border border-slate-200 rounded-md px-2.5 py-1.5 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
          >
            <option value="en">English</option>
            <option value="ta">தமிழ் (Tamil)</option>
            <option value="hi">हिन्दी (Hindi)</option>
          </select>
        </div>

        {/* Centered Form */}
        <div className="mx-auto w-full max-w-sm my-auto py-8">
          <div className="mb-7">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {mode === 'login' ? 'Log In' : t.register}
            </h1>
            <p className="text-xs text-slate-500 mt-1.5">
              {mode === 'login'
                ? 'Enter your email and password to login to our dashboard.'
                : 'Create your MSME borrower account to submit a loan application.'}
            </p>
          </div>

          <div>

            {error && (
              <div className="mb-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">{t.fullName}</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t.email}</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">{t.password}</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full flex items-center justify-center gap-2 rounded bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                <IconLock className="h-4 w-4" stroke={1.75} />
                {loading ? t.loading : mode === 'login' ? t.signIn : t.register}
              </button>
            </form>

            {isDemoEnabled && (
              <div className="mt-6 pt-4 border-t border-slate-100">
                <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider mb-2">
                  POC Role Quick-Fill (Synthetic Demo Accounts)
                </p>
                <div className="grid grid-cols-3 gap-2">
                  <button
                    type="button"
                    onClick={() => fillDemo('officer@crednexus.in')}
                    className="text-xs border border-slate-200 rounded py-1.5 px-2 text-slate-700 hover:bg-slate-50"
                  >
                    Credit Officer
                  </button>
                  <button
                    type="button"
                    onClick={() => fillDemo('borrower@crednexus.in')}
                    className="text-xs border border-slate-200 rounded py-1.5 px-2 text-slate-700 hover:bg-slate-50"
                  >
                    Borrower
                  </button>
                  <button
                    type="button"
                    onClick={() => fillDemo('admin@crednexus.in')}
                    className="text-xs border border-slate-200 rounded py-1.5 px-2 text-slate-700 hover:bg-slate-50"
                  >
                    Admin
                  </button>
                </div>
              </div>
            )}

            <p className="mt-5 text-xs text-slate-500">
              {mode === 'login' ? "Don't have an account? " : 'Already have an account? '}
              <button
                type="button"
                onClick={() => setMode(mode === 'login' ? 'register' : 'login')}
                className="font-medium text-slate-900 hover:underline"
              >
                {mode === 'login' ? 'Sign Up' : 'Log In'}
              </button>
            </p>
          </div>
        </div>

        <div className="text-[11px] text-slate-400">
          CredNexus MSME Underwriting · RBI &amp; Policy-Backed
        </div>
      </div>
    </div>
  );
};
