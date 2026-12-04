import React, { useState } from 'react';
import {
  IconCheck,
  IconEye,
  IconEyeOff,
  IconLanguage,
  IconLoader2,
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
    label: 'Officer',
    email: 'officer@crednexus.in',
    preview:
      'Credit Officer: Reviews MSME queue, GST/bank mismatches, CAM PDFs & sanctions.',
  },
  {
    id: 'borrower',
    label: 'Borrower',
    email: 'borrower@crednexus.in',
    preview:
      'MSME Borrower: Applies for credit, uploads docs, links AA/DigiLocker & Video KYC.',
  },
  {
    id: 'admin',
    label: 'Admin',
    email: 'admin@crednexus.in',
    preview:
      'Policy Admin: Manages 33 lending rules, model telemetry & audit trail.',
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
  const [showSecurityMore, setShowSecurityMore] = useState(false);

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
          ? 'Enter business/full name, valid email, and at least 8 password characters.'
          : 'Enter a valid email and password (at least 6 characters).'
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
    <div className="min-h-screen w-full bg-white flex flex-col lg:flex-row">
      {/* LEFT: Crisp Minimal White Login Column */}
      <div className="w-full lg:w-[420px] xl:w-[460px] shrink-0 bg-white flex flex-col justify-between px-6 py-6 sm:px-10 sm:py-8 min-h-screen lg:border-r lg:border-slate-100">
        {/* Top Logo + Language */}
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <img
              src="/assets/crednexus-mark.png"
              alt="CredNexus"
              className="h-9 w-9 rounded-xl object-contain p-0.5 bg-white"
            />
            <span className="text-xs font-bold tracking-[0.12em] text-slate-900 uppercase">
              CredNexus
            </span>
          </div>

          <div className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">
            <IconLanguage className="h-3.5 w-3.5 text-slate-500" stroke={1.75} />
            <select
              aria-label="Select language"
              value={language}
              onChange={(e) => onLanguageChange(e.target.value as Language)}
              className="compact-chip text-[11px] font-medium bg-transparent text-slate-700 focus:outline-none cursor-pointer"
            >
              <option value="en">EN</option>
              <option value="ta">தமிழ்</option>
              <option value="hi">हिन्दी</option>
            </select>
          </div>
        </div>

        {/* Center Minimal Form */}
        <div className="w-full max-w-[320px] mx-auto my-auto py-8 space-y-6">
          <div className="flex items-center gap-5 border-b border-slate-100 pb-2.5">
            <button
              type="button"
              onClick={() => handleModeSwitch('login')}
              className={`compact-chip text-xs font-semibold pb-1 border-b-2 transition-colors duration-150 cursor-pointer ${
                mode === 'login'
                  ? 'border-[#3b2878] text-slate-900'
                  : 'border-transparent text-slate-400 hover:text-slate-700'
              }`}
            >
              {t.signIn}
            </button>
            <button
              type="button"
              onClick={() => handleModeSwitch('register')}
              className={`compact-chip text-xs font-semibold pb-1 border-b-2 transition-colors duration-150 cursor-pointer ${
                mode === 'register'
                  ? 'border-[#3b2878] text-slate-900'
                  : 'border-transparent text-slate-400 hover:text-slate-700'
              }`}
            >
              {t.register}
            </button>
          </div>

          {error && (
            <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            {mode === 'register' && (
              <div>
                <label htmlFor="auth-fullname" className="block text-[11px] font-medium text-slate-400 mb-0.5">
                  {t.fullName}
                </label>
                <input
                  id="auth-fullname"
                  type="text"
                  required
                  placeholder="Sri Murugan Precision Works"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full border-b border-slate-200 bg-transparent py-2 text-sm font-medium text-slate-900 placeholder:text-slate-300 focus:outline-none focus:border-[#4c1d95] transition-colors duration-150"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-[11px] font-medium text-slate-400 mb-0.5">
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
                className="w-full border-b border-slate-200 bg-transparent py-2 text-sm font-medium text-[#4c1d95] placeholder:text-slate-300 focus:outline-none focus:border-[#4c1d95] transition-colors duration-150"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-0.5">
                <label htmlFor="auth-password" className="block text-[11px] font-medium text-slate-400">
                  {t.password}
                </label>
                {mode === 'register' && (
                  <span
                    className={`text-[10px] tabular-nums ${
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
                  placeholder="••••••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full border-b border-slate-200 bg-transparent pr-8 py-2 text-sm text-slate-900 placeholder:text-slate-300 focus:outline-none focus:border-[#4c1d95] transition-colors duration-150"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="compact-chip absolute right-0 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
                >
                  {showPassword ? (
                    <IconEyeOff className="h-4 w-4" stroke={1.75} />
                  ) : (
                    <IconEye className="h-4 w-4" stroke={1.75} />
                  )}
                </button>
              </div>
            </div>

            <div className="pt-2 flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => handleModeSwitch(mode === 'login' ? 'register' : 'login')}
                className="compact-chip text-[11px] font-medium text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
              >
                {mode === 'login' ? 'New borrower?' : 'Already registered?'}
              </button>

              <button
                type="submit"
                disabled={loading}
                className="inline-flex items-center justify-center gap-2 rounded-full bg-[#3b2878] px-7 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-white hover:bg-[#4c1d95] active:scale-[0.98] disabled:opacity-50 transition-all duration-150 cursor-pointer"
              >
                {loading && <IconLoader2 className="h-3.5 w-3.5 animate-spin" />}
                {loading ? t.loading : mode === 'login' ? 'Log In' : 'Register'}
              </button>
            </div>
          </form>

          {isDemoEnabled && (
            <div className="pt-4 border-t border-slate-100 space-y-2">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Quick-Fill Workspaces
              </div>
              <div className="grid grid-cols-3 gap-1.5">
                {DEMO_ROLES.map((item) => {
                  const isSelected = activeDemoRole?.id === item.id;
                  return (
                    <button
                      key={item.email}
                      type="button"
                      onClick={() => fillDemo(item.email)}
                      className={`compact-chip flex items-center justify-center gap-1 rounded-full border px-2.5 py-1.5 text-[11px] font-medium transition-all duration-150 active:scale-[0.98] cursor-pointer ${
                        isSelected
                          ? 'border-[#3b2878] bg-[#3b2878]/8 text-[#3b2878] font-semibold'
                          : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {isSelected && <IconCheck className="h-3 w-3 shrink-0" stroke={2.5} />}
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </div>
              {activeDemoRole && (
                <p className="text-[11px] text-slate-500 leading-relaxed pt-0.5">
                  {activeDemoRole.preview}
                </p>
              )}
            </div>
          )}
        </div>

        {/* Bottom Warning / Security Notice */}
        <div className="flex items-end justify-between gap-3 pt-4">
          <div className="text-[10px] text-slate-400 leading-relaxed max-w-[240px]">
            <div className="font-semibold text-slate-600 mb-0.5">Security Notice</div>
            {showSecurityMore
              ? 'All sessions are encrypted and every underwriting action is recorded in an immutable audit log.'
              : 'CredNexus never requires third-party browser plugins. Access is audit-logged.'}
          </div>
          <button
            type="button"
            onClick={() => setShowSecurityMore((prev) => !prev)}
            className="compact-chip rounded-full border border-slate-200 px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500 hover:bg-slate-50 transition-colors shrink-0 cursor-pointer"
          >
            {showSecurityMore ? 'Less' : 'More'}
          </button>
        </div>
      </div>

      {/* RIGHT: Deep Indigo / Violet Organic Vector Welcome Canvas */}
      <div
        className="hidden lg:flex flex-1 relative flex-col justify-center px-14 xl:px-20 text-white overflow-hidden"
        style={{
          background: 'linear-gradient(135deg, #271a5c 0%, #3b2878 48%, #221c56 100%)',
        }}
      >
        {/* Layered Organic Curves & Angled Gradient Pills (matching reference art + CN palette) */}
        <svg
          aria-hidden="true"
          viewBox="0 0 900 700"
          preserveAspectRatio="xMidYMid slice"
          className="pointer-events-none absolute inset-0 h-full w-full"
        >
          <defs>
            <linearGradient id="cnPink" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#ec4899" stopOpacity="0.88" />
              <stop offset="100%" stopColor="#7c3aed" stopOpacity="0.65" />
            </linearGradient>
            <linearGradient id="cnCyan" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#06b6d4" stopOpacity="0.85" />
              <stop offset="100%" stopColor="#10b981" stopOpacity="0.65" />
            </linearGradient>
            <linearGradient id="cnDeep" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#1e1548" stopOpacity="0.7" />
              <stop offset="100%" stopColor="#312e81" stopOpacity="0.3" />
            </linearGradient>
          </defs>

          {/* Soft organic blobs */}
          <path
            d="M0,0 C180,40 240,210 150,350 C70,480 180,620 0,700 Z"
            fill="url(#cnDeep)"
          />
          <path
            d="M420,0 C510,95 720,120 820,40 L900,0 Z"
            fill="url(#cnPink)"
          />
          <circle cx="780" cy="140" r="170" fill="#1b1444" fillOpacity="0.45" />

          {/* Angled pill capsules */}
          <rect
            x="660"
            y="85"
            width="280"
            height="92"
            rx="46"
            transform="rotate(-38 780 130)"
            fill="url(#cnCyan)"
          />
          <rect
            x="490"
            y="540"
            width="290"
            height="96"
            rx="48"
            transform="rotate(-38 620 590)"
            fill="url(#cnCyan)"
          />

          {/* Flowing ribbon stroke */}
          <path
            d="M-30,660 C80,580 120,420 220,425 C310,430 255,585 375,575 C490,565 620,415 745,295"
            fill="none"
            stroke="url(#cnPink)"
            strokeWidth="12"
            strokeLinecap="round"
            opacity="0.78"
          />
          <path
            d="M785,360 L875,270"
            fill="none"
            stroke="url(#cnPink)"
            strokeWidth="12"
            strokeLinecap="round"
            opacity="0.75"
          />
        </svg>

        {/* Hero Typography & Grounded Content */}
        <div className="relative z-10 max-w-lg space-y-6">
          <div className="space-y-3">
            <h1 className="text-4xl xl:text-5xl font-light tracking-tight text-white leading-[1.12]">
              Welcome to <strong className="font-bold">CredNexus</strong>
            </h1>
            <p className="text-sm xl:text-base text-indigo-100/90 leading-relaxed">
              Log in to evaluate MSME loan applications with verified GST filings, bank statements, ITRs, Account Aggregator, and DigiLocker KYC.
            </p>
          </div>

          <div className="space-y-3 pt-2">
            <div className="flex items-center gap-3 text-xs">
              <span className="h-7 w-7 rounded-full bg-emerald-400/20 border border-emerald-300/35 flex items-center justify-center shrink-0">
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none">
                  <rect x="4" y="5" width="16" height="14" rx="3" fill="#34d399" fillOpacity="0.25" stroke="#6ee7b7" strokeWidth="1.75" />
                  <path d="M8 10h8M8 14h4" stroke="#a7f3d0" strokeWidth="1.75" strokeLinecap="round" />
                  <circle cx="16.5" cy="14.5" r="2.5" fill="#10b981" />
                  <path d="M15.4 14.5l.8.8 1.5-1.5" stroke="#ffffff" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <div>
                <div className="font-semibold text-white">Cash-Flow &amp; KYC Verification</div>
                <div className="text-[11px] text-indigo-100/75">Bank statements, GST, ITR, Account Aggregator &amp; DigiLocker</div>
              </div>
            </div>

            <div className="flex items-center gap-3 text-xs">
              <span className="h-7 w-7 rounded-full bg-amber-300/20 border border-amber-200/35 flex items-center justify-center shrink-0">
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none">
                  <circle cx="10.5" cy="8.5" r="3.2" fill="#fcd34d" fillOpacity="0.35" stroke="#fde68a" strokeWidth="1.75" />
                  <path d="M4.5 18.5c.8-2.8 3.2-4.2 6-4.2 1.4 0 2.7.3 3.7 1" stroke="#fde68a" strokeWidth="1.75" strokeLinecap="round" />
                  <circle cx="17.5" cy="16.5" r="3" fill="#f59e0b" />
                  <path d="M16.2 16.5l.9.9 1.7-1.7" stroke="#ffffff" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <div>
                <div className="font-semibold text-white">Human Credit Officer Gate</div>
                <div className="text-[11px] text-indigo-100/75">Every sanction, rework, and rejection is officer-signed</div>
              </div>
            </div>

            <div className="flex items-center gap-3 text-xs">
              <span className="h-7 w-7 rounded-full bg-cyan-300/20 border border-cyan-200/35 flex items-center justify-center shrink-0">
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none">
                  <path d="M12 4v15M7 8h10" stroke="#a5f3fc" strokeWidth="1.75" strokeLinecap="round" />
                  <path d="M5 12l2-4 2 4a2.2 2.2 0 01-4 0zM15 12l2-4 2 4a2.2 2.2 0 01-4 0z" fill="#22d3ee" fillOpacity="0.3" stroke="#67e8f9" strokeWidth="1.4" strokeLinejoin="round" />
                  <path d="M9 19h6" stroke="#a5f3fc" strokeWidth="1.75" strokeLinecap="round" />
                </svg>
              </span>
              <div>
                <div className="font-semibold text-white">33 Auditable Policy Rules</div>
                <div className="text-[11px] text-indigo-100/75">Deterministic DSCR, FOIR, and compliance checks</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
