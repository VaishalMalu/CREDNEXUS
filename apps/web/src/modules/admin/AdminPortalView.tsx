import React, { useEffect, useState } from 'react';
import { IconActivityHeartbeat, IconShieldLock, IconAdjustmentsHorizontal, IconWorld } from '@tabler/icons-react';
import { api } from '../../services/api';

export const AdminPortalView: React.FC<{ role: string }> = ({ role }) => {
  const [subTab, setSubTab] = useState<'monitoring' | 'policies' | 'intel' | 'audit'>('monitoring');
  const [monitoring, setMonitoring] = useState<any>(null);
  const [policies, setPolicies] = useState<any[]>([]);
  const [intel, setIntel] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = async () => {
    const [m, p, pi, a] = await Promise.all([
      api.getMonitoring(),
      api.listPolicies(),
      api.getPolicyIntelligence(),
      api.getAuditLogs(),
    ]);
    setMonitoring(m);
    setPolicies(p);
    setIntel(pi);
    setAuditLogs(a);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleTogglePolicy = async (pol: any) => {
    if (role !== 'admin') return;
    await api.updatePolicy(pol.policy_id, pol.threshold, !pol.is_active);
    setNotice(`Updated policy ${pol.policy_id}`);
    loadAll();
  };

  return (
    <div className="space-y-5">
      <div
        className="relative overflow-hidden rounded-xl border border-slate-200 bg-white px-6 py-5 bg-cover bg-right shadow-sm"
        style={{
          backgroundImage:
            "linear-gradient(95deg, rgba(255,255,255,0.98) 48%, rgba(248,250,252,0.82) 78%, rgba(241,245,249,0.55) 100%), url('/assets/ai-solutions.png')",
        }}
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-slate-900/5 border border-slate-200 px-2.5 py-0.5 text-[11px] font-medium text-slate-700 mb-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-indigo-500" />
              Admin &amp; Governance Console
            </div>
            <h1 className="text-lg font-semibold text-slate-900 tracking-tight">
              Governance, Policy &amp; Agent Telemetry Console
            </h1>
            <p className="text-xs text-slate-600 mt-0.5 max-w-2xl">
              Monitor Agno agent latency, manage {policies.length} lending policies, inspect Government/RBI benchmarks, and audit SHA-256 logs.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium">
            <span className="rounded-lg bg-white/90 border border-slate-200 px-3 py-1.5 text-slate-700 shadow-xs tabular-nums">
              Policies: <strong className="text-slate-900">{policies.length}</strong>
            </span>
            <span className="rounded-lg bg-white/90 border border-slate-200 px-3 py-1.5 text-slate-700 shadow-xs tabular-nums">
              Audit Entries: <strong className="text-slate-900">{auditLogs.length}</strong>
            </span>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2.5">
        <button onClick={() => setSubTab('monitoring')} className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-lg transition-colors ${subTab === 'monitoring' ? 'bg-slate-900 text-white shadow-xs' : 'text-slate-600 hover:bg-slate-100'}`}>
          <IconActivityHeartbeat className="h-3.5 w-3.5" stroke={1.75} /> Agent &amp; LLM Telemetry
        </button>
        <button onClick={() => setSubTab('policies')} className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-lg transition-colors ${subTab === 'policies' ? 'bg-slate-900 text-white shadow-xs' : 'text-slate-600 hover:bg-slate-100'}`}>
          <IconAdjustmentsHorizontal className="h-3.5 w-3.5" stroke={1.75} /> Lending Policies ({policies.length})
        </button>
        <button onClick={() => setSubTab('intel')} className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-lg transition-colors ${subTab === 'intel' ? 'bg-slate-900 text-white shadow-xs' : 'text-slate-600 hover:bg-slate-100'}`}>
          <IconWorld className="h-3.5 w-3.5" stroke={1.75} /> Gov &amp; Private Policy Intel
        </button>
        <button onClick={() => setSubTab('audit')} className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-lg transition-colors ${subTab === 'audit' ? 'bg-slate-900 text-white shadow-xs' : 'text-slate-600 hover:bg-slate-100'}`}>
          <IconShieldLock className="h-3.5 w-3.5" stroke={1.75} /> Audit Hash Chain
        </button>
      </div>

      {notice && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">{notice}</div>}

      {subTab === 'monitoring' && monitoring && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-white border border-slate-200 rounded-xl p-3.5 shadow-xs">
              <div className="text-[11px] text-slate-500">Primary LLM (Ollama)</div>
              <div className="text-sm font-semibold text-slate-900 mt-0.5">
                {monitoring.llm_primary_health?.model} ({monitoring.llm_primary_health?.available ? 'Online' : 'Fallback Active'})
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-3.5 shadow-xs">
              <div className="text-[11px] text-slate-500">Total Agent Runs</div>
              <div className="text-sm font-semibold tabular-nums mt-0.5">{monitoring.total_agent_runs}</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-3.5 shadow-xs">
              <div className="text-[11px] text-slate-500">Avg Latency</div>
              <div className="text-sm font-semibold tabular-nums mt-0.5">{monitoring.avg_duration_ms} ms</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-3.5 shadow-xs">
              <div className="text-[11px] text-slate-500">Total Tokens</div>
              <div className="text-sm font-semibold tabular-nums mt-0.5">{monitoring.total_tokens}</div>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded p-4 overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-900 mb-2">Recent Agent Executions</h3>
            <table className="min-w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="text-left py-2 px-2">Run ID</th>
                  <th className="text-left py-2 px-2">Case</th>
                  <th className="text-left py-2 px-2">Agent</th>
                  <th className="text-left py-2 px-2">Model / Provider</th>
                  <th className="text-left py-2 px-2">Status</th>
                  <th className="text-right py-2 px-2">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {monitoring.recent_runs.map((r: any) => (
                  <tr key={r.run_id}>
                    <td className="py-1.5 px-2 font-mono">{r.run_id}</td>
                    <td className="py-1.5 px-2 font-mono">{r.case_id}</td>
                    <td className="py-1.5 px-2">{r.agent}</td>
                    <td className="py-1.5 px-2 font-mono text-[11px]">{r.model}</td>
                    <td className="py-1.5 px-2">{r.status}</td>
                    <td className="py-1.5 px-2 text-right tabular-nums">{r.duration_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === 'policies' && (
        <div className="bg-white border border-slate-200 rounded p-4 overflow-x-auto">
          <table className="min-w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="text-left py-2 px-2">ID</th>
                <th className="text-left py-2 px-2">Category</th>
                <th className="text-left py-2 px-2">Parameter</th>
                <th className="text-left py-2 px-2">Rule</th>
                <th className="text-left py-2 px-2">Severity</th>
                <th className="text-left py-2 px-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {policies.map((p) => (
                <tr key={p.policy_id}>
                  <td className="py-1.5 px-2 font-mono">{p.policy_id}</td>
                  <td className="py-1.5 px-2">{p.category}</td>
                  <td className="py-1.5 px-2">{p.parameter}</td>
                  <td className="py-1.5 px-2 font-mono">{p.operator} {p.threshold} {p.unit}</td>
                  <td className="py-1.5 px-2">{p.severity}</td>
                  <td className="py-1.5 px-2">
                    <button
                      disabled={role !== 'admin'}
                      onClick={() => handleTogglePolicy(p)}
                      className={`px-2 py-0.5 rounded text-[11px] font-medium ${p.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}
                    >
                      {p.is_active ? 'ACTIVE' : 'DISABLED'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subTab === 'intel' && intel && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-2">
              Government & Public MSME Context (Agno Runtime: {intel.agno_runtime_available ? 'Active' : 'Fallback'})
            </h3>
            {intel.public_india_context?.map((c: any) => (
              <div key={c.indicator_id} className="p-2.5 rounded bg-slate-50 border border-slate-200 text-xs mb-2">
                <div className="font-semibold text-slate-900">{c.indicator}: {Number(c.value).toLocaleString('en-IN')} {c.unit}</div>
                <div className="text-slate-600">{c.source} ({c.reference_date}) — {c.use_limit}</div>
              </div>
            ))}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-3">
              <div>
                <div className="text-xs font-semibold text-slate-800 mb-1.5">Government / Regulatory Reference Rules ({intel.gov_regulatory_policies?.length || 0})</div>
                {intel.gov_regulatory_policies?.map((p: any) => (
                  <div key={p.policy_id} className="p-2 border border-slate-100 rounded text-[11px] mb-1.5">
                    <span className="font-mono font-semibold">{p.policy_id}</span>: {p.rule_text}
                  </div>
                ))}
              </div>
              <div>
                <div className="text-xs font-semibold text-slate-800 mb-1.5">Public Data Sources (RBI, Udyam, MoSPI)</div>
                {intel.public_source_registry?.map((s: any) => (
                  <div key={s.public_source_id} className="p-2 border border-slate-100 rounded text-[11px] mb-1.5">
                    <div className="font-semibold text-slate-900">{s.publisher} — {s.dataset}</div>
                    <div className="text-slate-600">{s.crednexus_use}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {subTab === 'audit' && (
        <div className="bg-white border border-slate-200 rounded p-4 overflow-x-auto">
          <table className="min-w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="text-left py-2 px-2">Event ID</th>
                <th className="text-left py-2 px-2">Case</th>
                <th className="text-left py-2 px-2">Actor</th>
                <th className="text-left py-2 px-2">Action</th>
                <th className="text-left py-2 px-2">SHA-256 Event Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {auditLogs.map((a) => (
                <tr key={a.event_id}>
                  <td className="py-1.5 px-2 font-mono">{a.event_id}</td>
                  <td className="py-1.5 px-2 font-mono">{a.case_id}</td>
                  <td className="py-1.5 px-2">{a.actor_type} ({a.actor_id})</td>
                  <td className="py-1.5 px-2">{a.action}</td>
                  <td className="py-1.5 px-2 font-mono text-[10px] text-slate-500">{a.event_hash?.slice(0, 24)}…</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
