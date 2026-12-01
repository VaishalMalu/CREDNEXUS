import React, { useEffect, useState } from 'react';
import {
  IconBuildingBank,
  IconLogout,
  IconSearch,
  IconTable,
  IconShieldCheck,
  IconActivityHeartbeat,
} from '@tabler/icons-react';
import { api, AuthUser } from './services/api';
import { formatINR, Language, TRANSLATIONS } from './i18n/translations';
import { AuthView } from './modules/auth/AuthView';
import { CaseWorkspaceView } from './modules/underwriting/CaseWorkspaceView';
import { BorrowerPortalView } from './modules/borrower/BorrowerPortalView';
import { AdminPortalView } from './modules/admin/AdminPortalView';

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

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Top Navigation */}
      <header className="bg-white border-b border-slate-200 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded bg-slate-900 text-white flex items-center justify-center">
              <IconBuildingBank className="h-4 w-4" stroke={1.75} />
            </div>
            <div>
              <div className="text-sm font-semibold text-slate-900">{t.appTitle}</div>
              <div className="text-[11px] text-slate-500">{user.full_name} · {user.role.toUpperCase()}</div>
            </div>
          </div>

          <nav className="flex items-center gap-1">
            {user.role !== 'borrower' && (
              <button
                onClick={() => { setSection('queue'); setSelectedCaseId(null); }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium ${
                  section === 'queue' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <IconTable className="h-3.5 w-3.5" stroke={1.75} />
                {t.queue} ({totalCases})
              </button>
            )}
            <button
              onClick={() => { setSection('borrower'); setSelectedCaseId(null); }}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium ${
                section === 'borrower' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <IconShieldCheck className="h-3.5 w-3.5" stroke={1.75} />
              Borrower Portal
            </button>
            {(user.role === 'admin' || user.role === 'credit_officer') && (
              <button
                onClick={() => { setSection('admin'); setSelectedCaseId(null); }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium ${
                  section === 'admin' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <IconActivityHeartbeat className="h-3.5 w-3.5" stroke={1.75} />
                {t.monitoring}
              </button>
            )}
          </nav>
        </div>

        <div className="flex items-center gap-3">
          <select
            aria-label="Language"
            value={language}
            onChange={(e) => handleLanguageChange(e.target.value as Language)}
            className="text-xs border border-slate-300 rounded px-2 py-1.5 bg-white text-slate-700"
          >
            <option value="en">English</option>
            <option value="ta">தமிழ்</option>
            <option value="hi">हिन्दी</option>
          </select>
          <button
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 text-xs text-slate-600 hover:text-slate-900 border border-slate-200 rounded px-2.5 py-1.5"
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
          <div className="space-y-4">
            <div
              className="rounded-lg border border-slate-200 bg-white px-5 py-4 bg-cover bg-right"
              style={{ backgroundImage: "linear-gradient(90deg, rgba(255,255,255,0.97) 55%, rgba(255,255,255,0.65) 100%), url('/assets/light-folds.jpg')" }}
            >
              <h1 className="text-base font-semibold text-slate-900">MSME Underwriting Application Queue</h1>
              <p className="text-xs text-slate-600 mt-0.5">
                Inspect borrower financials, run multi-agent investigations, and issue evidence-backed credit decisions.
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="relative flex-1 max-w-sm">
                <IconSearch className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" stroke={1.75} />
                <input
                  type="text"
                  placeholder="Search business name, case ID, or borrower ID..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-xs bg-white border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-slate-900"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="text-xs border border-slate-300 rounded px-3 py-2 bg-white"
              >
                <option value="">All Statuses</option>
                <option value="SUBMITTED">SUBMITTED</option>
                <option value="READY_FOR_REVIEW">READY_FOR_REVIEW</option>
                <option value="EVIDENCE_REQUESTED">EVIDENCE_REQUESTED</option>
                <option value="APPROVED">APPROVED</option>
                <option value="REJECTED">REJECTED</option>
              </select>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <table className="min-w-full text-xs">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="text-left py-2.5 px-4">Case ID</th>
                    <th className="text-left py-2.5 px-4">MSME Business</th>
                    <th className="text-left py-2.5 px-4">Sector</th>
                    <th className="text-left py-2.5 px-4">State</th>
                    <th className="text-right py-2.5 px-4">Requested</th>
                    <th className="text-left py-2.5 px-4">Status</th>
                    <th className="text-right py-2.5 px-4">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {cases.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-slate-500">{t.noRecords}</td>
                    </tr>
                  ) : (
                    cases.map((c) => (
                      <tr key={c.case_id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-4 font-mono font-medium text-slate-900">{c.case_id}</td>
                        <td className="py-2.5 px-4 font-medium text-slate-900">{c.business_name}</td>
                        <td className="py-2.5 px-4 text-slate-600">{c.sector}</td>
                        <td className="py-2.5 px-4 text-slate-600">{c.state}</td>
                        <td className="py-2.5 px-4 text-right tabular-nums font-medium">{formatINR(c.requested_amount_inr)}</td>
                        <td className="py-2.5 px-4">
                          <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium text-[11px]">
                            {c.status}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          <button
                            onClick={() => setSelectedCaseId(c.case_id)}
                            className="rounded bg-slate-900 text-white px-3 py-1 text-[11px] font-medium hover:bg-slate-800"
                          >
                            Open Desk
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
