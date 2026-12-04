import React, { useState } from 'react';
import {
  IconCheck,
  IconEye,
  IconEyeOff,
  IconFileCheck,
  IconLanguage,
  IconLoader2,
  IconLock,
  IconShieldCheck,
  IconUserCheck,
} from '@tabler/icons-react';
import { api, AuthUser } from '../../api';
import { Language, TRANSLATIONS } from '../../i18n/translations';
import { AlertBanner } from '../../components';

interface AuthViewProps {
  language: Language;
  onLanguageChange: (lang: Language) => void;
  onAuthenticated: (user: AuthUser) => void;
}

const DEMO_ROLES = [
  {
    id: 'officer',
    label: 'Credit Officer',
    hint: 'Queue, CAM & sanction',
    email: 'officer@crednexus.in',
    preview:
      'Reviews the MSME queue, inspects GST vs. bank cash flows, generates CAM PDFs, and signs off on sanctions.',
  },
  {
    id: 'borrower',
    label: 'MSME Borrower',
    hint: 'Apply, docs & KYC',
    email: 'borrower@crednexus.in',
    preview:
      'Submits loan requests, uploads bank/GST/ITR files, links Account Aggregator & DigiLocker, and completes Video KYC.',
  },
  {
    id: 'admin',
    label: 'Policy Admin',
    hint: 'Policies & audit log',
    email: 'admin@crednexus.in',
    preview:
      'Manages lending policy thresholds, monitors model latency, and inspects the tamper-evident audit trail.',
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

  const activeDemoRole =
    mode === 'login' ? DEMO_ROLES.find((r) => r.email === email.trim().toLowerCase()) || null : null;

  const minPasswordLen = mode === 'register' ? 8 : 6;
  const isFormValid =
    email.trim().includes('@') &&
    password.length >= minPasswordLen &&
    (mode === 'login' || fullName.trim().length >= 2);

  const handleModeSwitch = (nextMode: 'login' | 'register') => {
    setMode(nextMode);
    setError(null);
    if (nextMode === 'register' && activeDemoRole) {
      setEmail('');
      setPassword('');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isFormValid) {
      setError(
        mode === 'register'
          ? 'Please enter your business/full name, a valid email, and at least 8 characters for your password.'
          : 'Please enter a valid email and password (at least 6 characters).'
      );
      return;
    }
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
    <div className="min-h-screen bg-stone-100 flex items-center justify-center p-0 sm:p-4 lg:p-6">
      <div className="w-full max-w-6xl min-h-screen sm:min-h-[660px] bg-white sm:rounded-2xl sm:border sm:border-stone-200 sm:shadow-sm overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        {/* Left Grounded Underwriting Context Panel */}
        <div
          className="hidden lg:flex lg:col-span-5 relative flex-col justify-between p-10 text-white bg-slate-950 bg-cover bg-center"
          style={{
            backgroundImage:
              "linear-gradient(170deg, rgba(15,23,42,0.88) 0%, rgba(15,23,42,0.78) 55%, rgba(15,23,42,0.94) 100%), url('/assets/msme-workshop.jpg')",
          }}
        >
          <div className="flex items-center gap-3">
            <img
              src="/assets/crednexus-mark.png"
              alt="CredNexus"
              className="h-10 w-10 rounded-xl object-contain p-0.5 bg-white border border-white/20"
            />
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">{t.appTitle}</div>
              <div className="text-[11px] text-slate-300">MSME Credit Appraisal &amp; Operations</div>
            </div>
          </div>

          <div className="space-y-6 my-auto py-8">
            <div className="space-y-3">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                MSME Lending Desk
              </div>
              <h2 className="text-fluid-display font-semibold tracking-tight text-white">
                MSME loan appraisal, backed by verified cash flows.
              </h2>
              <p className="text-sm text-slate-300 leading-relaxed">
                Review GST filings, bank statements, ITRs, Account Aggregator pulls, and DigiLocker KYC together—so credit officers can issue fast, documented decisions.
              </p>
            </div>

            <div className="space-y-3 pt-1">
              <div className="flex items-start gap-3 rounded-xl bg-slate-900/75 border border-white/10 p-3.5">
                <IconFileCheck className="h-4 w-4 text-emerald-300 shrink-0 mt-0.5" stroke={1.75} />
                <div className="text-xs leading-relaxed">
                  <div className="font-medium text-white">Cash-Flow &amp; KYC Verification</div>
                  <div className="text-slate-300">
                    Upload bank or GST PDFs, fetch records via Account Aggregator or DigiLocker, and complete Video KYC in English, Tamil, or Hindi.
                  </div>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl bg-slate-900/75 border border-white/10 p-3.5">
                <IconUserCheck className="h-4 w-4 text-amber-200 shrink-0 mt-0.5" stroke={1.75} />
                <div className="text-xs leading-relaxed">
                  <div className="font-medium text-white">Human-in-the-Loop Decisions</div>
                  <div className="text-slate-300">
                    Automated checks compute DSCR, FOIR, and policy rules; a credit officer reviews every case and signs off.
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="flex items-start gap-2.5 rounded-xl bg-slate-900/80 border border-white/10 px-3.5 py-2.5 text-xs text-slate-300">
            <IconShieldCheck className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" stroke={1.75} />
            <span className="leading-relaxed">
              Every sanction, rework request, and rejection is logged with officer rationale.
            </span>
          </div>
        </div>

        {/* Right Authentication & Onboarding Pane */}
        <div className="lg:col-span-7 bg-white flex flex-col justify-between p-4 sm:p-8 lg:p-12">
          {/* Top utility bar */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <img
                src="/assets/crednexus-mark.png"
                alt="CredNexus"
                className="h-8 w-8 rounded-lg object-contain p-0.5 bg-white border border-stone-200 lg:hidden shrink-0"
              />
              <span className="text-xs font-semibold tracking-tight text-slate-800 truncate lg:hidden">
                {t.appTitle}
              </span>
              <span className="hidden lg:inline-flex items-center gap-1.5 text-xs font-medium text-slate-500">
                <IconShieldCheck className="h-3.5 w-3.5 text-emerald-600" stroke={1.75} />
                Encrypted session · Audit-logged access
              </span>
            </div>

            <div className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1 shrink-0">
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
          <div className="mx-auto w-full max-w-md my-auto py-6 sm:py-8">
            {/* Mode Switcher */}
            <div className="inline-flex w-full rounded-xl bg-stone-100 p-1 mb-6 border border-stone-200/80">
              <button
                type="button"
                onClick={() => handleModeSwitch('login')}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition-all duration-150 cursor-pointer ${
                  mode === 'login'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.signIn}
              </button>
              <button
                type="button"
                onClick={() => handleModeSwitch('register')}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition-all duration-150 cursor-pointer ${
                  mode === 'register'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.register}
              </button>
            </div>

            <div className="mb-5">
              <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                {mode === 'login' ? 'Sign in to CredNexus' : 'Open an MSME borrower account'}
              </h1>
              <p className="text-xs text-slate-500 mt-1.5 leading-relaxed">
                {mode === 'login'
                  ? 'Enter your work or borrower email to open your underwriting queue or loan application.'
                  : 'Register with your business name and email to submit a loan request and upload GST or bank statements.'}
              </p>
            </div>

            {error && (
              <div className="mb-4">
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
                    className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 focus:border-slate-500 transition-colors duration-150"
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
                  className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 focus:border-slate-500 transition-colors duration-150"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label htmlFor="auth-password" className="block text-xs font-medium text-slate-700">
                    {t.password}
                  </label>
                  {mode === 'register' && (
                    <span
                      className={`text-[11px] tabular-nums ${
                        password.length >= 8 ? 'text-emerald-700 font-medium' : 'text-slate-400'
                      }`}
                    >
                      {password.length}/8 min chars
                    </span>
                  )}
                </div>
                <div className="relative">
                  <input
                    id="auth-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-xl border border-stone-300 bg-white pl-3.5 pr-16 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 focus:border-slate-500 transition-colors duration-150"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="compact-chip absolute right-2 top-1/2 -translate-y-1/2 inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-500 hover:text-slate-800 hover:bg-stone-100 transition-colors duration-150 cursor-pointer"
                  >
                    {showPassword ? (
                      <>
                        <IconEyeOff className="h-3.5 w-3.5" stroke={1.75} />
                        <span>Hide</span>
                      </>
                    ) : (
                      <>
                        <IconEye className="h-3.5 w-3.5" stroke={1.75} />
                        <span>Show</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-medium text-white hover:bg-slate-800 active:scale-[0.99] disabled:opacity-50 transition-all duration-150 cursor-pointer"
              >
                {loading ? (
                  <IconLoader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <IconLock className="h-4 w-4" stroke={1.75} />
                )}
                {loading ? t.loading : mode === 'login' ? t.signIn : t.register}
              </button>
            </form>

            {isDemoEnabled && (
              <div className="mt-6 pt-5 border-t border-stone-100 space-y-2.5">
                <div className="flex items-center justify-between">
                  <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                    Quick-Fill Workspaces
                  </p>
                  {activeDemoRole && (
                    <span className="text-[11px] font-medium text-emerald-700">
                      Ready to sign in as {activeDemoRole.label}
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {DEMO_ROLES.map((item) => {
                    const isSelected = activeDemoRole?.id === item.id;
                    return (
                      <button
                        key={item.email}
                        type="button"
                        onClick={() => fillDemo(item.email)}
                        className={`text-left rounded-xl border px-3 py-2.5 transition-all duration-150 active:scale-[0.99] cursor-pointer ${
                          isSelected
                            ? 'border-slate-900 bg-slate-50 ring-1 ring-slate-900/10'
                            : 'border-stone-200 bg-stone-50/70 hover:bg-stone-100 hover:border-stone-300'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-xs font-semibold text-slate-900">{item.label}</span>
                          {isSelected && <IconCheck className="h-3.5 w-3.5 text-slate-900 shrink-0" stroke={2.25} />}
                        </div>
                        <div className="text-[11px] text-slate-500 mt-0.5">{item.hint}</div>
                      </button>
                    );
                  })}
                </div>
                {activeDemoRole && (
                  <p className="rounded-xl bg-stone-50 border border-stone-200/80 px-3 py-2 text-[11px] text-slate-600 leading-relaxed">
                    <strong className="text-slate-800">{activeDemoRole.label}:</strong> {activeDemoRole.preview}
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 pt-4 border-t border-stone-100">
            <span>CredNexus MSME Underwriting · RBI &amp; Policy-Backed</span>
            <span>Languages: EN · தமிழ் · हिन्दी</span>
          </div>
        </div>
      </div>
    </div>
  );
};
