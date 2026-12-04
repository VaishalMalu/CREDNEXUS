import React, { useEffect, useState } from 'react';
import {
  IconActivityHeartbeat,
  IconAlertTriangle,
  IconArrowRight,
  IconBuildingBank,
  IconChecklist,
  IconCurrencyRupee,
  IconFolderOpen,
  IconLanguage,
  IconLogout,
  IconSearch,
  IconShieldCheck,
  IconTable,
} from '@tabler/icons-react';
import { api, AuthUser } from './services/api';
import { formatINR, Language, TRANSLATIONS } from './i18n/translations';
import { AuthView } from './modules/auth/AuthView';
import { CaseWorkspaceView } from './modules/underwriting/CaseWorkspaceView';
import { BorrowerPortalView } from './modules/borrower/BorrowerPortalView';
import { AdminPortalView } from './modules/admin/AdminPortalView';
import { BannerHero, EmptyState, KpiTile, LoadingSkeleton, StatusPill, SurfaceCard } from './components';

const STATUS_FILTERS = [
  { value: '', label: 'All' },
  { value: 'SUBMITTED', label: 'Submitted' },
  { value: 'READY_FOR_REVIEW', label: 'Ready for Review' },
  { value: 'EVIDENCE_REQUESTED', label: 'Evidence Requested' },
  { value: 'APPROVED', label: 'Approved' },
  { value: 'REJECTED', label: 'Rejected' },
];

export function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [language, setLanguage] = useState<Language>('en');
  const [initializing, setInitializing] = useState(true);
  const [cases, setCases] = useState<any[]>([]);
  const [casesLoading, setCasesLoading] = useState(false);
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
    setCasesLoading(true);
    try {
      const res = await api.listApplications({
        search: search || undefined,
        status: statusFilter || undefined,
      });
      setCases(res.items);
      setTotalCases(res.total);
    } finally {
      setCasesLoading(false);
    }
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
    return (
      <div className="min-h-screen bg-stone-50 flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <LoadingSkeleton rows={2} label="Loading CredNexus..." />
        </div>
      </div>
    );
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

  // Real metrics derived strictly from loaded queue items
  const reviewPendingCount = cases.filter(
    (c) => c.status === 'READY_FOR_REVIEW' || c.status === 'SUBMITTED'
  ).length;
  const attentionCount = cases.filter(
    (c) => c.status === 'EVIDENCE_REQUESTED' || c.status === 'RETURN_FOR_REWORK'
  ).length;
  const totalRequestedVolume = cases.reduce(
    (sum, c) => sum + (Number(c.requested_amount_inr) || 0),
    0
  );

  return (
    <div className="min-h-screen bg-stone-100/70 flex flex-col text-slate-900">
      {/* Top Enterprise Navigation */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur-md border-b border-stone-200/90">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-5">
            <div className="flex items-center gap-3">
              <div className="h-9 w-9 rounded-xl bg-slate-900 text-amber-200 flex items-center justify-center shadow-xs">
                <IconBuildingBank className="h-4.5 w-4.5" stroke={1.75} />
              </div>
              <div>
                <div className="text-sm font-semibold tracking-tight text-slate-900">{t.appTitle}</div>
                <div className="text-[11px] text-slate-500">
                  {user.full_name} · <span className="uppercase font-medium text-slate-600">{user.role.replace('_', ' ')}</span>
                </div>
              </div>
            </div>

            <nav className="flex items-center gap-1 rounded-xl bg-stone-100 p-1 border border-stone-200/70">
              {user.role !== 'borrower' && (
                <button
                  onClick={() => {
                    setSection('queue');
                    setSelectedCaseId(null);
                  }}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                    section === 'queue'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <IconTable className="h-3.5 w-3.5" stroke={1.75} />
                  <span>{t.queue}</span>
                  <span className="rounded-full bg-stone-200/80 px-1.5 py-0.2 text-[10px] font-semibold tabular-nums text-slate-700">
                    {totalCases}
                  </span>
                </button>
              )}
              <button
                onClick={() => {
                  setSection('borrower');
                  setSelectedCaseId(null);
                }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                  section === 'borrower'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <IconShieldCheck className="h-3.5 w-3.5" stroke={1.75} />
                Borrower Portal
              </button>
              {(user.role === 'admin' || user.role === 'credit_officer') && (
                <button
                  onClick={() => {
                    setSection('admin');
                    setSelectedCaseId(null);
                  }}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                    section === 'admin'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <IconActivityHeartbeat className="h-3.5 w-3.5" stroke={1.75} />
                  {t.monitoring}
                </button>
              )}
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            <div className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-stone-50 px-2.5 py-1.5">
              <IconLanguage className="h-3.5 w-3.5 text-slate-500" stroke={1.75} />
              <select
                aria-label="Language"
                value={language}
                onChange={(e) => handleLanguageChange(e.target.value as Language)}
                className="text-xs font-medium bg-transparent text-slate-700 focus:outline-none cursor-pointer"
              >
                <option value="en">English</option>
                <option value="ta">தமிழ்</option>
                <option value="hi">हिन्दी</option>
              </select>
            </div>
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 hover:text-slate-900 bg-white border border-stone-200 hover:border-stone-300 rounded-xl px-3 py-1.5 transition-colors cursor-pointer"
            >
              <IconLogout className="h-3.5 w-3.5" stroke={1.75} />
              {t.logout}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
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
          <div className="space-y-5">
            <BannerHero
              imageSrc="/assets/light-folds.jpg"
              badge={
                <>
                  <span className="h-1.5 w-1.5 rounded-full bg-indigo-500" />
                  Credit Officer Underwriting Queue
                </>
              }
              title="MSME Underwriting Application Queue"
              subtitle="Inspect verified borrower cash flows, trigger multi-agent investigations, and issue evidence-backed credit decisions."
              rightSlot={
                <div className="rounded-xl border border-stone-200 bg-white/95 px-3.5 py-2 text-xs text-slate-600 shadow-xs">
                  {t.humanGateNote}
                </div>
              }
            />

            {/* Real-Data Queue KPI Row */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
              <KpiTile
                label="Matching Applications"
                value={totalCases}
                hint="Total applications matching filter"
                icon={<IconFolderOpen className="h-4.5 w-4.5" stroke={1.75} />}
                accent="slate"
                loading={casesLoading && cases.length === 0}
              />
              <KpiTile
                label="Ready / Submitted"
                value={reviewPendingCount}
                hint="In current queue view"
                icon={<IconChecklist className="h-4.5 w-4.5" stroke={1.75} />}
                accent="indigo"
                loading={casesLoading && cases.length === 0}
              />
              <KpiTile
                label="Evidence Requested"
                value={attentionCount}
                hint="Awaiting borrower documents"
                icon={<IconAlertTriangle className="h-4.5 w-4.5" stroke={1.75} />}
                accent="amber"
                loading={casesLoading && cases.length === 0}
              />
              <KpiTile
                label="Visible Credit Volume"
                value={formatINR(totalRequestedVolume)}
                hint="Sum of requested facilities on page"
                icon={<IconCurrencyRupee className="h-4.5 w-4.5" stroke={1.75} />}
                accent="emerald"
                loading={casesLoading && cases.length === 0}
              />
            </div>

            {/* Enterprise Queue Data Table */}
            <SurfaceCard
              flush
              title="Active Loan Cases"
              description="Select any MSME case to open the full underwriting desk, evidence graph, and CAM approval drawer."
              action={
                <div className="relative w-full sm:w-72">
                  <IconSearch className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" stroke={1.75} />
                  <input
                    type="text"
                    placeholder="Search business, case ID, borrower..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="w-full pl-8 pr-3 py-1.5 text-xs bg-white border border-stone-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-500"
                  />
                </div>
              }
            >
              {/* Status Filter Pills */}
              <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 border-b border-stone-100 bg-stone-50/50">
                <div className="flex flex-wrap items-center gap-1.5">
                  {STATUS_FILTERS.map((f) => {
                    const active = statusFilter === f.value;
                    return (
                      <button
                        key={f.value || 'ALL'}
                        type="button"
                        onClick={() => setStatusFilter(f.value)}
                        className={`rounded-full px-3 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                          active
                            ? 'bg-slate-900 text-white'
                            : 'bg-white text-slate-600 border border-stone-200 hover:bg-stone-100'
                        }`}
                      >
                        {f.label}
                      </button>
                    );
                  })}
                </div>
                <span className="text-[11px] text-slate-500 tabular-nums">
                  Showing <strong className="text-slate-800">{cases.length}</strong> of{' '}
                  <strong className="text-slate-800">{totalCases}</strong>
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="min-w-full text-xs">
                  <thead className="bg-stone-50 text-slate-500 border-b border-stone-200/80 uppercase text-[10px] tracking-wider">
                    <tr>
                      <th className="text-left py-3 px-5 font-semibold">Case ID</th>
                      <th className="text-left py-3 px-4 font-semibold">MSME Business</th>
                      <th className="text-left py-3 px-4 font-semibold">Sector</th>
                      <th className="text-left py-3 px-4 font-semibold">State</th>
                      <th className="text-right py-3 px-4 font-semibold">Requested Facility</th>
                      <th className="text-left py-3 px-4 font-semibold">Status</th>
                      <th className="text-right py-3 px-5 font-semibold">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {cases.length === 0 ? (
                      <tr>
                        <td colSpan={7} className="p-6">
                          <EmptyState
                            compact
                            icon={<IconFolderOpen className="h-4 w-4" stroke={1.75} />}
                            title={t.noRecords}
                            description="Try clearing your search query or switching the status filter."
                          />
                        </td>
                      </tr>
                    ) : (
                      cases.map((c) => (
                        <tr
                          key={c.case_id}
                          onClick={() => setSelectedCaseId(c.case_id)}
                          className="group hover:bg-stone-50/90 transition-colors cursor-pointer"
                        >
                          <td className="py-3 px-5 font-mono text-[11px] font-semibold text-slate-800">
                            {c.case_id}
                          </td>
                          <td className="py-3 px-4 font-semibold text-slate-900">
                            {c.business_name}
                          </td>
                          <td className="py-3 px-4 text-slate-600">{c.sector}</td>
                          <td className="py-3 px-4 text-slate-600">{c.state}</td>
                          <td className="py-3 px-4 text-right tabular-nums font-semibold text-slate-900">
                            {formatINR(c.requested_amount_inr)}
                          </td>
                          <td className="py-3 px-4">
                            <StatusPill label={c.status} />
                          </td>
                          <td className="py-3 px-5 text-right">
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
            </SurfaceCard>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
