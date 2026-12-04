import React, { useEffect, useState } from 'react';
import {
  IconBuildingBank,
  IconLogout,
  IconSearch,
  IconLayoutGrid,
  IconUserCheck,
  IconActivityHeartbeat,
  IconArrowRight,
  IconClockHour4,
  IconCircleCheck,
  IconCurrencyRupee,
} from '@tabler/icons-react';
import { api, AuthUser } from './services/api';
import { formatINR, Language, TRANSLATIONS } from './i18n/translations';
import { AuthView } from './modules/auth/AuthView';
import { CaseWorkspaceView } from './modules/underwriting/CaseWorkspaceView';
import { BorrowerPortalView } from './modules/borrower/BorrowerPortalView';
import { AdminPortalView } from './modules/admin/AdminPortalView';
import { KpiTile, StatusPill } from './components/ui';

export function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [language, setLanguage] = useState<Language>('en');
  const [initializing, setInitializing] = useState(true);
  const [cases, setCases] = useState<any[]>([]);
  const [totalCases, setTotalCases] = useState(0);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [section, setSection] = useState<'queue' | 'borrower' | 'admin'>('queue');

  const t = TRANSLATIONS[language];

  useEffect(() => {
    const token = api.getToken();
    if (!token) {
      setInitializing(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        setLanguage(u.preferred_language || 'en');
        if (u.role === 'borrower') setSection('borrower');
      })
      .catch(() => api.setToken(null))
      .finally(() => setInitializing(false));
  }, []);

  const loadCases = async () => {
    if (!user) return;
    const res = await api.listApplications({ search: search || undefined, status: statusFilter || undefined });
    setCases(res.items);
    setTotalCases(res.total);
  };

  useEffect(() => {
    if (user) loadCases();
  }, [user, search, statusFilter]);

  const handleLanguageChange = async (lang: Language) => {
    setLanguage(lang);
    if (user) {
      try {
        await api.updateLanguage(lang);
      } catch {
        // ignore
      }
    }
  };

  const handleLogout = () => {
    api.setToken(null);
    setUser(null);
    setSelectedCaseId(null);
  };

  if (initializing) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading CredNexus...</div>;
  }

  if (!user) {
    return (
      <AuthView
        language={language}
        onLanguageChange={handleLanguageChange}
        onAuthenticated={(u) => {
          setUser(u);
          setLanguage(u.preferred_language || 'en');
          setSection(u.role === 'borrower' ? 'borrower' : u.role === 'admin' ? 'admin' : 'queue');
        }}
      />
    );
  }

  const readyCount = cases.filter((c) => c.status === 'READY_FOR_REVIEW' || c.status === 'SUBMITTED').length;
  const approvedCount = cases.filter((c) => c.status === 'APPROVED').length;
  const totalRequestedVolume = cases.reduce((acc, c) => acc + Number(c.requested_amount_inr || 0), 0);

  return (
    <div className="min-h-screen bg-slate-50/80 flex flex-col">
      {/* Top Navigation */}
      <header className="sticky top-0 z-20 bg-white/95 backdrop-blur border-b border-slate-200 px-6 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-3">
            <img
              src="/assets/crednexus-mark.png"
              alt="CredNexus"
              className="h-9 w-9 rounded-xl object-contain p-0.5 bg-white border border-slate-200 shadow-xs"
            />
            <div>
              <div className="text-sm font-semibold text-slate-900 leading-tight">{t.appTitle}</div>
              <div className="text-[11px] text-slate-500">{user.full_name} · {user.role.replace('_', ' ').toUpperCase()}</div>
            </div>
          </div>

          <nav className="flex items-center gap-1 bg-slate-100/80 p-1 rounded-xl border border-slate-200/70">
            {user.role !== 'borrower' && (
              <button
                onClick={() => { setSection('queue'); setSelectedCaseId(null); }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  section === 'queue' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <IconLayoutGrid className="h-3.5 w-3.5" stroke={1.75} />
                {t.queue} ({totalCases})
              </button>
            )}
            <button
              onClick={() => { setSection('borrower'); setSelectedCaseId(null); }}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                section === 'borrower' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <IconUserCheck className="h-3.5 w-3.5" stroke={1.75} />
              Borrower Portal
            </button>
            {(user.role === 'admin' || user.role === 'credit_officer') && (
              <button
                onClick={() => { setSection('admin'); setSelectedCaseId(null); }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  section === 'admin' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <IconActivityHeartbeat className="h-3.5 w-3.5" stroke={1.75} />
                {t.monitoring}
              </button>
            )}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          <select
            aria-label="Language"
            value={language}
            onChange={(e) => handleLanguageChange(e.target.value as Language)}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-slate-900/15"
          >
            <option value="en">English</option>
            <option value="ta">தமிழ் (Tamil)</option>
            <option value="hi">हिन्दी (Hindi)</option>
          </select>
          <button
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 bg-white border border-slate-200 rounded-lg px-3 py-1.5 hover:bg-slate-50 transition-colors"
          >
            <IconLogout className="h-3.5 w-3.5" stroke={1.75} />
            {t.logout}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-6">
        {selectedCaseId ? (
          <CaseWorkspaceView
            caseId={selectedCaseId}
            language={language}
            onBack={() => { setSelectedCaseId(null); loadCases(); }}
          />
        ) : section === 'borrower' ? (
          <BorrowerPortalView language={language} cases={cases} onRefresh={loadCases} />
        ) : section === 'admin' ? (
          <AdminPortalView role={user.role} />
        ) : (
          <div className="space-y-5">
            <div
              className="rounded-xl border border-slate-200 bg-white px-6 py-4 bg-cover bg-right shadow-[0_1px_2px_rgba(15,23,42,0.04)] flex items-center justify-between gap-4"
              style={{ backgroundImage: "linear-gradient(90deg, rgba(255,255,255,0.97) 55%, rgba(255,255,255,0.72) 100%), url('/assets/light-folds.jpg')" }}
            >
              <div>
                <h1 className="text-base font-semibold text-slate-900">MSME Underwriting Application Queue</h1>
                <p className="text-xs text-slate-600 mt-0.5">
                  Inspect borrower financials, run multi-agent investigations, and issue evidence-backed credit decisions.
                </p>
              </div>
              <img
                src="/assets/credit-officer-desk.jpg"
                alt="Credit Officer Underwriting Desk"
                className="hidden sm:block h-14 w-24 rounded-lg object-cover border border-slate-200 shadow-xs shrink-0"
              />
            </div>

            {/* Live KPI Summary Strip */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
              <KpiTile
                label="Total Applications"
                value={totalCases}
                hint="Active & historical MSME cases"
                tone="indigo"
                icon={<IconLayoutGrid className="h-4 w-4" stroke={1.75} />}
              />
              <KpiTile
                label="Pending Officer Review"
                value={readyCount}
                hint="Submitted or ready for decision"
                tone="amber"
                icon={<IconClockHour4 className="h-4 w-4" stroke={1.75} />}
              />
              <KpiTile
                label="Approved Sanctions"
                value={approvedCount}
                hint="Human-approved cases in view"
                tone="emerald"
                icon={<IconCircleCheck className="h-4 w-4" stroke={1.75} />}
              />
              <KpiTile
                label="Requested Volume (Page)"
                value={formatINR(totalRequestedVolume)}
                hint="Sum of visible loan requests"
                tone="blue"
                icon={<IconCurrencyRupee className="h-4 w-4" stroke={1.75} />}
              />
            </div>

            {/* Search & Quick Filter Pills */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="relative flex-1 min-w-[220px] max-w-sm">
                <IconSearch className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" stroke={1.75} />
                <input
                  type="text"
                  placeholder="Search business name, case ID, or borrower ID..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-slate-900/15"
                />
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {[
                  { value: '', label: 'All' },
                  { value: 'SUBMITTED', label: 'Submitted' },
                  { value: 'READY_FOR_REVIEW', label: 'Ready' },
                  { value: 'EVIDENCE_REQUESTED', label: 'Evidence Needed' },
                  { value: 'APPROVED', label: 'Approved' },
                  { value: 'REJECTED', label: 'Rejected' },
                ].map((opt) => (
                  <button
                    key={opt.value || 'ALL'}
                    type="button"
                    onClick={() => setStatusFilter(opt.value)}
                    className={`rounded-full px-3 py-1.5 text-[11px] font-medium border transition-colors cursor-pointer ${
                      statusFilter === opt.value
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Queue Table */}
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <table className="min-w-full text-xs">
                <thead className="bg-slate-50/80 text-slate-500 border-b border-slate-200 uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="text-left py-3 px-4 font-semibold">Case ID</th>
                    <th className="text-left py-3 px-4 font-semibold">MSME Business</th>
                    <th className="text-left py-3 px-4 font-semibold">Sector</th>
                    <th className="text-left py-3 px-4 font-semibold">Stage</th>
                    <th className="text-right py-3 px-4 font-semibold">Requested</th>
                    <th className="text-left py-3 px-4 font-semibold">Status</th>
                    <th className="text-right py-3 px-4 font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {cases.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-10 text-center text-slate-500">{t.noRecords}</td>
                    </tr>
                  ) : (
                    cases.map((c) => (
                      <tr
                        key={c.case_id}
                        onClick={() => setSelectedCaseId(c.case_id)}
                        className="hover:bg-slate-50/90 transition-colors cursor-pointer"
                      >
                        <td className="py-3 px-4 font-mono font-medium text-slate-700">
                          <div>{c.case_id}</div>
                          {c.rework_loop_count > 0 && (
                            <span className="inline-block mt-0.5 rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[10px] font-sans text-amber-800">
                              Loop #{c.rework_loop_count}
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-semibold text-slate-900">{c.business_name}</div>
                          <div className="text-[11px] text-slate-500">{c.state}</div>
                        </td>
                        <td className="py-3 px-4 text-slate-600">{c.sector}</td>
                        <td className="py-3 px-4 text-slate-600 font-mono text-[11px]">{c.current_stage || '—'}</td>
                        <td className="py-3 px-4 text-right tabular-nums font-semibold text-slate-900">{formatINR(c.requested_amount_inr)}</td>
                        <td className="py-3 px-4">
                          <StatusPill label={c.status} />
                        </td>
                        <td className="py-3 px-4 text-right">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedCaseId(c.case_id);
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 text-white px-3 py-1.5 text-[11px] font-medium hover:bg-slate-800 transition-colors cursor-pointer"
                          >
                            Open Desk
                            <IconArrowRight className="h-3 w-3" stroke={2} />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
