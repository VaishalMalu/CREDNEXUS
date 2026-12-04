import React, { useState } from 'react';
import {
  IconBuildingBank,
  IconEye,
  IconEyeOff,
  IconFileCheck,
  IconLanguage,
  IconLock,
  IconShieldCheck,
  IconUserCheck,
} from '@tabler/icons-react';
import { api, AuthUser } from '../../services/api';
import { Language, TRANSLATIONS } from '../../i18n/translations';
import { AlertBanner } from '../../components';

interface AuthViewProps {
  language: Language;
  onLanguageChange: (lang: Language) => void;
  onAuthenticated: (user: AuthUser) => void;
}

const DEMO_ROLES = [
  {
    label: 'Credit Officer',
    hint: 'Underwriting desk & queue',
    email: 'officer@crednexus.in',
  },
  {
    label: 'MSME Borrower',
    hint: 'Apply, upload & KYC',
    email: 'borrower@crednexus.in',
  },
  {
    label: 'Policy Admin',
    hint: 'Rules, telemetry & audit',
    email: 'admin@crednexus.in',
  },
] as const;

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
  const [showPassword, setShowPassword] = useState(false);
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
    <div className="min-h-screen bg-stone-100/80 flex items-center justify-center p-0 sm:p-4 lg:p-6">
      <div className="w-full max-w-6xl min-h-screen sm:min-h-[680px] bg-white sm:rounded-3xl sm:border sm:border-stone-200/90 sm:shadow-xl overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        {/* Left Reassuring Enterprise Showcase Panel */}
        <div
          className="hidden lg:flex lg:col-span-5 relative flex-col justify-between p-10 text-white bg-slate-950 bg-cover bg-center"
          style={{
            backgroundImage:
              "linear-gradient(165deg, rgba(15,23,42,0.82) 0%, rgba(15,23,42,0.68) 55%, rgba(15,23,42,0.90) 100%), url('/assets/msme-workshop.jpg')",
          }}
        >
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-white/10 ring-1 ring-white/20 backdrop-blur-xs flex items-center justify-center">
              <IconBuildingBank className="h-5 w-5 text-amber-200" stroke={1.75} />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">{t.appTitle}</div>
              <div className="text-[11px] text-slate-300">{t.appSubtitle}</div>
            </div>
          </div>

          <div className="space-y-6 my-auto py-8">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/10 border border-white/15 px-3 py-1 text-[11px] font-medium text-amber-100">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              Transparent MSME Credit Evaluation
            </div>

            <div className="space-y-3">
              <h2 className="text-[28px] font-semibold leading-[1.2] tracking-tight text-white">
                Clarity for borrowers. Confidence for credit officers.
              </h2>
              <p className="text-sm text-slate-300 leading-relaxed">
                Every credit decision starts with verified cash flows — connecting Bank Statements, GST, ITR,
                Account Aggregator, and DigiLocker into one explainable workspace.
              </p>
            </div>

            <div className="space-y-3 pt-2">
              <div className="flex items-start gap-3 rounded-xl bg-white/5 border border-white/10 p-3 backdrop-blur-xs">
                <IconFileCheck className="h-4 w-4 text-emerald-300 shrink-0 mt-0.5" stroke={1.75} />
                <div className="text-xs leading-relaxed">
                  <div className="font-medium text-white">Guided Evidence Collection</div>
                  <div className="text-slate-300">
                    Upload PDFs, link RBI Account Aggregator, or verify in English, Tamil, or Hindi.
                  </div>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl bg-white/5 border border-white/10 p-3 backdrop-blur-xs">
                <IconUserCheck className="h-4 w-4 text-amber-200 shrink-0 mt-0.5" stroke={1.75} />
                <div className="text-xs leading-relaxed">
                  <div className="font-medium text-white">Deterministic &amp; Human-Gated</div>
                  <div className="text-slate-300">
                    Auditable policy rules and financial math — never black-box automated rejections.
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="flex items-start gap-2.5 rounded-xl bg-slate-900/70 border border-white/10 px-3.5 py-2.5 text-xs text-slate-200">
            <IconShieldCheck className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" stroke={1.75} />
            <span className="leading-relaxed">{t.humanGateNote}</span>
          </div>
        </div>

        {/* Right Authentication & Onboarding Pane */}
        <div className="lg:col-span-7 bg-white flex flex-col justify-between p-6 sm:p-10 lg:p-12">
          {/* Top utility bar */}
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-2.5 text-slate-900">
              <div className="h-8 w-8 rounded-lg bg-slate-900 text-white flex items-center justify-center lg:hidden">
                <IconBuildingBank className="h-4 w-4" stroke={1.75} />
              </div>
              <span className="text-xs font-semibold tracking-tight text-slate-700 lg:hidden">
                {t.appTitle}
              </span>
              <span className="hidden lg:inline-flex items-center gap-1.5 text-xs font-medium text-slate-500">
                <IconShieldCheck className="h-3.5 w-3.5 text-emerald-600" stroke={1.75} />
                Encrypted session · RBI-aligned audit trail
              </span>
            </div>

            <div className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1">
              <IconLanguage className="h-3.5 w-3.5 text-slate-500" stroke={1.75} />
              <select
                aria-label="Select language"
                value={language}
                onChange={(e) => onLanguageChange(e.target.value as Language)}
                className="text-xs font-medium bg-transparent text-slate-700 focus:outline-none cursor-pointer"
              >
                <option value="en">English</option>
                <option value="ta">தமிழ் (Tamil)</option>
                <option value="hi">हिन्दी (Hindi)</option>
              </select>
            </div>
          </div>

          {/* Centered Form */}
          <div className="mx-auto w-full max-w-md my-auto py-8">
            {/* Mode Switcher */}
            <div className="inline-flex w-full rounded-xl bg-stone-100 p-1 mb-6 border border-stone-200/70">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition-all ${
                  mode === 'login'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.signIn}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition-all ${
                  mode === 'register'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.register}
              </button>
            </div>

            <div className="mb-6">
              <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                {mode === 'login' ? 'Welcome back' : 'Start your MSME application'}
              </h1>
              <p className="text-xs text-slate-500 mt-1.5 leading-relaxed">
                {mode === 'login'
                  ? 'Sign in with your CredNexus email to access your borrower portal or underwriting desk.'
                  : 'Create a borrower account in seconds. You can upload bank statements, GST returns, or connect Account Aggregator next.'}
              </p>
            </div>

            {error && (
              <div className="mb-5">
                <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div>
                  <label htmlFor="auth-fullname" className="block text-xs font-medium text-slate-700 mb-1.5">
                    {t.fullName}
                  </label>
                  <input
                    id="auth-fullname"
                    type="text"
                    required
                    placeholder="e.g. Sri Murugan Precision Works"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 focus:border-slate-500 transition-colors"
                  />
                </div>
              )}

              <div>
                <label htmlFor="auth-email" className="block text-xs font-medium text-slate-700 mb-1.5">
                  {t.email}
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="name@company.in"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 focus:border-slate-500 transition-colors"
                />
              </div>

              <div>
                <label htmlFor="auth-password" className="block text-xs font-medium text-slate-700 mb-1.5">
                  {t.password}
                </label>
                <div className="relative">
                  <input
                    id="auth-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    placeholder="••••••••••••"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-xl border border-stone-300 bg-white pl-3.5 pr-10 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 focus:border-slate-500 transition-colors"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 hover:text-slate-700 transition-colors"
                  >
                    {showPassword ? (
                      <IconEyeOff className="h-4 w-4" stroke={1.75} />
                    ) : (
                      <IconEye className="h-4 w-4" stroke={1.75} />
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-medium text-white shadow-xs hover:bg-slate-800 disabled:opacity-50 transition-colors cursor-pointer"
              >
                <IconLock className="h-4 w-4" stroke={1.75} />
                {loading ? t.loading : mode === 'login' ? t.signIn : t.register}
              </button>
            </form>

            {isDemoEnabled && (
              <div className="mt-7 pt-5 border-t border-stone-100">
                <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2.5">
                  Quick-Fill Demo Workspaces
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {DEMO_ROLES.map((item) => (
                    <button
                      key={item.email}
                      type="button"
                      onClick={() => fillDemo(item.email)}
                      className="text-left rounded-xl border border-stone-200 bg-stone-50/70 px-3 py-2 hover:bg-stone-100 hover:border-stone-300 transition-colors cursor-pointer"
                    >
                      <div className="text-xs font-semibold text-slate-800">{item.label}</div>
                      <div className="text-[10px] text-slate-500 mt-0.5">{item.hint}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 pt-4 border-t border-stone-100">
            <span>CredNexus MSME Underwriting · RBI &amp; Policy-Backed</span>
            <span>Multilingual: EN · தமிழ் · हिन्दी</span>
          </div>
        </div>
      </div>
    </div>
  );
};
