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
    hint: 'Queue & sanction',
    email: 'officer@crednexus.in',
    preview:
      'Reviews the MSME queue, inspects GST vs. bank cash flows, generates CAM PDFs, and signs off on sanctions.',
  },
  {
    id: 'borrower',
    label: 'MSME Borrower',
    hint: 'Apply & KYC',
    email: 'borrower@crednexus.in',
    preview:
      'Submits loan requests, uploads bank/GST/ITR files, links Account Aggregator & DigiLocker, and completes Video KYC.',
  },
  {
    id: 'admin',
    label: 'Policy Admin',
    hint: 'Rules & audit',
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
    <div className="min-h-screen bg-slate-100 flex items-center justify-center p-0 sm:p-5 lg:p-8">
      <div className="w-full max-w-6xl min-h-screen sm:min-h-[660px] bg-white sm:rounded-2xl sm:border sm:border-slate-200/90 sm:shadow-lg overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        {/* LEFT: Clean White Login & Registration Column */}
        <div className="lg:col-span-5 bg-white flex flex-col justify-between p-5 sm:p-8 lg:p-10">
          {/* Top Brand + Language */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <img
                src="/assets/crednexus-mark.png"
                alt="CredNexus"
                className="h-9 w-9 rounded-xl object-contain p-0.5 bg-white border border-slate-200 shrink-0"
              />
              <div className="min-w-0">
                <div className="text-sm font-bold tracking-tight text-slate-900 truncate">CredNexus</div>
                <div className="text-[10px] font-medium text-slate-500 truncate">MSME Credit Desk</div>
              </div>
            </div>

            <div className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 shrink-0">
              <IconLanguage className="h-3.5 w-3.5 text-slate-500" stroke={1.75} />
              <select
                aria-label="Select language"
                value={language}
                onChange={(e) => onLanguageChange(e.target.value as Language)}
                className="text-xs font-medium bg-transparent text-slate-700 focus:outline-none cursor-pointer"
              >
                <option value="en">EN</option>
                <option value="ta">தமிழ்</option>
                <option value="hi">हिन्दी</option>
              </select>
            </div>
          </div>

          {/* Center Form */}
          <div className="my-auto py-6 sm:py-8 space-y-5">
            {/* Mode Switcher */}
            <div className="inline-flex w-full rounded-xl bg-slate-100 p-1 border border-slate-200/70">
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

            <div>
              <h1 className="text-xl font-semibold tracking-tight text-slate-900">
                {mode === 'login' ? 'Sign in to your account' : 'Create borrower account'}
              </h1>
              <p className="text-xs text-slate-500 mt-1">
                {mode === 'login'
                  ? 'Access your MSME loan portal or underwriting queue.'
                  : 'Register to submit your loan request and upload GST or bank statements.'}
              </p>
            </div>

            {error && (
              <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div>
                  <label htmlFor="auth-fullname" className="block text-[11px] font-medium text-slate-600 mb-1">
                    {t.fullName}
                  </label>
                  <input
                    id="auth-fullname"
                    type="text"
                    required
                    placeholder="e.g. Sri Murugan Precision Works"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full border-b-2 border-slate-200 bg-transparent px-1 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-indigo-700 transition-colors duration-150"
                  />
                </div>
              )}

              <div>
                <label htmlFor="auth-email" className="block text-[11px] font-medium text-slate-600 mb-1">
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
                  className="w-full border-b-2 border-slate-200 bg-transparent px-1 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-indigo-700 transition-colors duration-150"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="auth-password" className="block text-[11px] font-medium text-slate-600">
                    {t.password}
                  </label>
                  {mode === 'register' && (
                    <span
                      className={`text-[11px] tabular-nums ${
                        password.length >= 8 ? 'text-emerald-700 font-medium' : 'text-slate-400'
                      }`}
                    >
                      {password.length}/8 min
                    </span>
                  )}
                </div>
                <div className="relative">
                  <input
                    id="auth-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    placeholder="Enter password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full border-b-2 border-slate-200 bg-transparent pl-1 pr-14 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-indigo-700 transition-colors duration-150"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="compact-chip absolute right-0 top-1/2 -translate-y-1/2 inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-500 hover:text-slate-900 transition-colors duration-150 cursor-pointer"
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

              <div className="pt-2 flex items-center justify-between gap-3">
                <span className="text-[11px] text-slate-400">
                  {activeDemoRole ? `Role: ${activeDemoRole.label}` : 'Encrypted session'}
                </span>
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center justify-center gap-2 rounded-full bg-indigo-900 px-6 py-2.5 text-xs font-semibold tracking-wide text-white hover:bg-indigo-800 active:scale-[0.98] disabled:opacity-50 transition-all duration-150 cursor-pointer"
                >
                  {loading ? (
                    <IconLoader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <IconLock className="h-3.5 w-3.5" stroke={1.75} />
                  )}
                  {loading ? t.loading : mode === 'login' ? t.signIn : t.register}
                </button>
              </div>
            </form>

            {isDemoEnabled && (
              <div className="pt-4 border-t border-slate-100 space-y-2">
                <div className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                  Quick-Fill Workspaces
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {DEMO_ROLES.map((item) => {
                    const isSelected = activeDemoRole?.id === item.id;
                    return (
                      <button
                        key={item.email}
                        type="button"
                        onClick={() => fillDemo(item.email)}
                        className={`text-left rounded-xl border px-2.5 py-2 transition-all duration-150 active:scale-[0.99] cursor-pointer ${
                          isSelected
                            ? 'border-indigo-800 bg-indigo-50/70 ring-1 ring-indigo-800/15'
                            : 'border-slate-200 bg-slate-50/70 hover:bg-slate-100'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[11px] font-semibold text-slate-900">{item.label}</span>
                          {isSelected && <IconCheck className="h-3 w-3 text-indigo-800 shrink-0" stroke={2.5} />}
                        </div>
                        <div className="text-[10px] text-slate-500 mt-0.5">{item.hint}</div>
                      </button>
                    );
                  })}
                </div>
                {activeDemoRole && (
                  <p className="rounded-lg bg-slate-50 border border-slate-200/80 px-2.5 py-1.5 text-[11px] text-slate-600 leading-relaxed">
                    <strong className="text-slate-800">{activeDemoRole.label}:</strong> {activeDemoRole.preview}
                  </p>
                )}
              </div>
            )}
          </div>

          {/* Bottom grounded note */}
          <div className="pt-4 border-t border-slate-100 text-[11px] text-slate-400 leading-relaxed">
            <strong className="text-slate-500">Audit-logged access:</strong> Every sanction, rework request, and rejection requires a human credit officer rationale.
          </div>
        </div>

        {/* RIGHT: Deep Indigo / Violet Branded Welcome Panel */}
        <div
          className="hidden lg:flex lg:col-span-7 relative flex-col justify-between p-12 text-white overflow-hidden"
          style={{
            background:
              'radial-gradient(circle at 88% 18%, rgba(217, 70, 239, 0.34) 0%, transparent 42%), radial-gradient(circle at 18% 82%, rgba(16, 185, 129, 0.22) 0%, transparent 45%), linear-gradient(135deg, #1e1b4b 0%, #312e81 52%, #172554 100%)',
          }}
        >
          {/* Subtle decorative wave curves matching brand palette */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-24 -bottom-24 h-96 w-96 rounded-full border-[28px] border-cyan-400/10"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -left-16 top-16 h-72 w-72 rounded-full border-[2px] border-fuchsia-400/15"
          />

          <div className="relative z-10 flex items-center justify-between text-xs text-indigo-200/90">
            <span>CredNexus Underwriting Platform</span>
            <span>RBI &amp; Policy-Backed MSME Lending</span>
          </div>

          <div className="relative z-10 my-auto space-y-6 max-w-xl">
            <div className="space-y-3">
              <h2 className="text-4xl font-light tracking-tight text-white leading-tight">
                Welcome to <strong className="font-bold">CredNexus</strong>
              </h2>
              <p className="text-sm text-indigo-100/90 leading-relaxed">
                MSME credit appraisal backed by verified cash flows — connecting Bank Statements, GST filings, ITRs, Account Aggregator, and DigiLocker in one desk.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-2">
              <div className="rounded-xl bg-white/10 border border-white/15 p-4 space-y-1.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-white">
                  <IconFileCheck className="h-4 w-4 text-emerald-300 shrink-0" stroke={1.75} />
                  Cash-Flow &amp; KYC Verification
                </div>
                <p className="text-xs text-indigo-100/80 leading-relaxed">
                  Upload PDFs, pull records via AA &amp; DigiLocker, and complete Video KYC in EN, தமிழ், or हिन्दी.
                </p>
              </div>
              <div className="rounded-xl bg-white/10 border border-white/15 p-4 space-y-1.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-white">
                  <IconUserCheck className="h-4 w-4 text-amber-200 shrink-0" stroke={1.75} />
                  Human-Gated Decisions
                </div>
                <p className="text-xs text-indigo-100/80 leading-relaxed">
                  Deterministic DSCR, FOIR, and 33 policy checks—reviewed and signed off by a credit officer.
                </p>
              </div>
            </div>
          </div>

          <div className="relative z-10 flex items-center gap-2 text-xs text-indigo-200/85">
            <IconShieldCheck className="h-4 w-4 text-emerald-300 shrink-0" stroke={1.75} />
            <span>{t.humanGateNote}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
