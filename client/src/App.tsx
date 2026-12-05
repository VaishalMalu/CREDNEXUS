import React, { useEffect, useState } from 'react';
import {
  IconActivityHeartbeat,
  IconLayoutGrid,
  IconLogout,
  IconUserCheck,
} from '@tabler/icons-react';
import { api } from './api';
import type { LoanApplicationSummary } from './@types';
import { useAuth } from './hooks';
import { Language, TRANSLATIONS } from './i18n/translations';
import { AuthView, OnboardingWalkthrough } from './features/auth';
import { BorrowerPortalView } from './features/borrower';
import { AdminPortalView } from './features/admin';
import { CaseWorkspaceView, UnderwritingQueueView } from './features/underwriting';

export function App() {
  const { user, setUser, language, setLanguage, initializing, changeLanguage, logout } = useAuth();
  const [cases, setCases] = useState<LoanApplicationSummary[]>([]);
  const [totalCases, setTotalCases] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const parseRouteFromHash = (): { section: 'queue' | 'borrower' | 'admin'; caseId: string | null } => {
    const h = window.location.hash.replace(/^#\/?/, '');
    if (h.startsWith('cases/')) {
      const cid = decodeURIComponent(h.slice(6).split('/')[0] || '');
      if (cid) return { section: 'queue', caseId: cid };
    }
    if (h === 'borrower') return { section: 'borrower', caseId: null };
    if (h === 'admin') return { section: 'admin', caseId: null };
    return { section: 'queue', caseId: null };
  };

  const initialRoute = parseRouteFromHash();
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(initialRoute.caseId);
  const [section, setSection] = useState<'queue' | 'borrower' | 'admin'>(initialRoute.section);
  const [showWalkthrough, setShowWalkthrough] = useState(false);

  useEffect(() => {
    const onHashChange = () => {
      const next = parseRouteFromHash();
      setSection(next.section);
      setSelectedCaseId(next.caseId);
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    if (initializing) return;
    if (!user) {
      if (window.location.hash !== '#/login') {
        window.location.hash = '#/login';
      }
      return;
    }
    const targetHash = selectedCaseId
      ? `#/cases/${encodeURIComponent(selectedCaseId)}`
      : `#/${section}`;
    if (window.location.hash !== targetHash) {
      window.location.hash = targetHash;
    }
  }, [initializing, user, section, selectedCaseId]);

  const t = TRANSLATIONS[language];

  useEffect(() => {
    if (!user) {
      setShowWalkthrough(false);
      return;
    }
    if (user.role === 'borrower') setSection('borrower');
    const seenKey = `crednexus_onboarding_seen_${user.user_id}`;
    if (localStorage.getItem(seenKey) !== '1') {
      setShowWalkthrough(true);
    }
  }, [user?.user_id, user?.role]);

  const loadCases = async (targetPage = page) => {
    if (!user) return;
    const res = await api.listApplications({
      page: targetPage,
      search: search || undefined,
      status: statusFilter || undefined,
    });
    setCases(res.items);
    setTotalCases(res.total);
  };

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter]);

  useEffect(() => {
    if (!user) return;
    loadCases(page);
    if (section === 'queue' && !selectedCaseId) {
      const timer = setInterval(() => {
        loadCases(page);
      }, 15000);
      return () => clearInterval(timer);
    }
  }, [user, page, search, statusFilter, section, selectedCaseId]);

  const handleLogout = () => {
    logout();
    setSelectedCaseId(null);
  };

  if (initializing) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Loading CredNexus...
      </div>
    );
  }

  if (!user) {
    return (
      <AuthView
        language={language}
        onLanguageChange={changeLanguage}
        onAuthenticated={(u) => {
          setUser(u);
          setLanguage(u.preferred_language || 'en');
          setSection(u.role === 'borrower' ? 'borrower' : u.role === 'admin' ? 'admin' : 'queue');
        }}
      />
    );
  }

  if (showWalkthrough) {
    return (
      <OnboardingWalkthrough
        onComplete={() => {
          localStorage.setItem(`crednexus_onboarding_seen_${user.user_id}`, '1');
          setShowWalkthrough(false);
        }}
      />
    );
  }

  return (
    <div className="min-h-screen bg-slate-50/80 flex flex-col">
      {/* Top Navigation */}
      <header className="smart-compact-header sticky top-0 z-20 bg-white/95 backdrop-blur border-b border-slate-200 px-3 sm:px-6 py-2.5 sm:py-3">
        <div className="max-w-7xl mx-auto flex flex-wrap lg:flex-nowrap items-center justify-between gap-2.5 sm:gap-4">
          {/* Brand */}
          <div className="flex items-center gap-2.5 min-w-0 flex-1 lg:flex-initial">
            <img
              src="/assets/crednexus-mark.png"
              alt="CredNexus"
              className="h-9 w-9 rounded-xl object-contain p-0.5 bg-white border border-slate-200 shadow-xs shrink-0"
            />
            <div className="min-w-0">
              <div className="text-sm font-semibold text-slate-900 leading-tight truncate">{t.appTitle}</div>
              <div className="text-[11px] text-slate-500 truncate">
                {user.full_name} · {user.role.replace('_', ' ').toUpperCase()}
              </div>
            </div>
          </div>

          {/* Right Utilities (stays on Row 1 on mobile) */}
          <div className="flex items-center gap-2 shrink-0 lg:order-3">
            <button
              type="button"
              onClick={() => setShowWalkthrough(true)}
              className="compact-chip text-[11px] font-medium text-slate-600 hover:text-[#3b2878] bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 hover:bg-indigo-50/60 transition-colors cursor-pointer"
            >
              Tour
            </button>
            <select
              aria-label="Language"
              value={language}
              onChange={(e) => changeLanguage(e.target.value as Language)}
              className="text-xs border border-slate-300 rounded-lg px-2 sm:px-2.5 py-1.5 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-slate-900/15"
            >
              <option value="en">EN</option>
              <option value="ta">தமிழ்</option>
              <option value="hi">हिन्दी</option>
            </select>
            <button
              onClick={handleLogout}
              aria-label={t.logout}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 bg-white border border-slate-200 rounded-lg px-2.5 sm:px-3 py-1.5 hover:bg-slate-50 transition-colors cursor-pointer"
            >
              <IconLogout className="h-3.5 w-3.5 shrink-0" stroke={1.75} />
              <span className="hidden sm:inline">{t.logout}</span>
            </button>
          </div>

          {/* Segmented Navigation (only shown when user has multiple sections) */}
          {user.role !== 'borrower' && (
            <nav className="w-full lg:w-auto lg:order-2 flex items-center gap-1 bg-slate-100/80 p-1 rounded-xl border border-slate-200/70 overflow-x-auto no-scrollbar">
              <button
                onClick={() => {
                  setSection('queue');
                  setSelectedCaseId(null);
                }}
                className={`inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors duration-150 cursor-pointer whitespace-nowrap shrink-0 flex-1 lg:flex-initial ${
                  section === 'queue'
                    ? 'bg-white text-[#3b2878] font-semibold shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <IconLayoutGrid className="h-3.5 w-3.5 shrink-0" stroke={1.75} />
                <span>{t.queue} ({totalCases})</span>
              </button>
              <button
                onClick={() => {
                  setSection('borrower');
                  setSelectedCaseId(null);
                }}
                className={`inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors duration-150 cursor-pointer whitespace-nowrap shrink-0 flex-1 lg:flex-initial ${
                  section === 'borrower'
                    ? 'bg-white text-[#3b2878] font-semibold shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <IconUserCheck className="h-3.5 w-3.5 shrink-0" stroke={1.75} />
                <span>Borrower Portal</span>
              </button>
              {(user.role === 'admin' || user.role === 'credit_officer') && (
                <button
                  onClick={() => {
                    setSection('admin');
                    setSelectedCaseId(null);
                  }}
                  className={`inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors duration-150 cursor-pointer whitespace-nowrap shrink-0 flex-1 lg:flex-initial ${
                    section === 'admin'
                      ? 'bg-white text-[#3b2878] font-semibold shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <IconActivityHeartbeat className="h-3.5 w-3.5 shrink-0" stroke={1.75} />
                  <span>{t.monitoring}</span>
                </button>
              )}
            </nav>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="smart-compact-main flex-1 max-w-7xl w-full mx-auto px-3 sm:px-6 py-4 sm:py-6">
        {selectedCaseId ? (
          <CaseWorkspaceView
            caseId={selectedCaseId}
            language={language}
            onBack={() => {
              setSelectedCaseId(null);
              loadCases();
            }}
          />
        ) : section === 'borrower' ? (
          <BorrowerPortalView language={language} cases={cases} onRefresh={loadCases} />
        ) : section === 'admin' ? (
          <AdminPortalView role={user.role} />
        ) : (
          <UnderwritingQueueView
            language={language}
            userName={user.full_name}
            cases={cases}
            totalCases={totalCases}
            page={page}
            onPageChange={setPage}
            search={search}
            onSearchChange={setSearch}
            statusFilter={statusFilter}
            onStatusFilterChange={setStatusFilter}
            onSelectCase={setSelectedCaseId}
            onOpenTelemetry={
              user.role === 'admin' || user.role === 'credit_officer'
                ? () => setSection('admin')
                : undefined
            }
          />
        )}
      </main>
    </div>
  );
}

export default App;
