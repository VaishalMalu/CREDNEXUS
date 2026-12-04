import React, { useEffect, useState } from 'react';
import {
  IconActivityHeartbeat,
  IconAdjustmentsHorizontal,
  IconClock,
  IconCpu,
  IconGauge,
  IconHash,
  IconPlayerPlay,
  IconShieldLock,
  IconWorld,
} from '@tabler/icons-react';
import { api } from '../../api';
import {
  AlertBanner,
  BannerHero,
  EmptyState,
  KpiTile,
  LoadingSkeleton,
  StatusPill,
  SurfaceCard,
} from '../../components';

export const AdminPortalView: React.FC<{ role: string }> = ({ role }) => {
  const [subTab, setSubTab] = useState<'monitoring' | 'policies' | 'intel' | 'audit'>('monitoring');
  const [monitoring, setMonitoring] = useState<any>(null);
  const [policies, setPolicies] = useState<any[]>([]);
  const [intel, setIntel] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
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
    } catch (err: any) {
      setError(err.message || 'Failed to load governance console data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleTogglePolicy = async (pol: any) => {
    if (role !== 'admin') return;
    setTogglingId(pol.policy_id);
    setError(null);
    try {
      await api.updatePolicy(pol.policy_id, pol.threshold, !pol.is_active);
      setNotice(`Updated policy ${pol.policy_id} (${!pol.is_active ? 'ACTIVE' : 'DISABLED'}).`);
      await loadAll();
    } catch (err: any) {
      setError(err.message || `Failed to update policy ${pol.policy_id}`);
    } finally {
      setTogglingId(null);
    }
  };

  const activePolicyCount = policies.filter((p) => p.is_active).length;

  return (
    <div className="space-y-5">
      {/* Branded Governance Hero Banner with light-spheres.jpg */}
      <BannerHero
        variant="brand"
        imageSrc="/assets/light-spheres.jpg"
        badge={
          <>
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Admin &amp; Governance Console
          </>
        }
        title="Governance, Policy &amp; Agent Telemetry Console"
        subtitle={`Monitor agent latency, manage ${policies.length} lending policies, inspect Government & RBI benchmarks, and verify SHA-256 audit logs.`}
        rightSlot={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="rounded-full bg-white/15 border border-white/20 px-3.5 py-1.5 text-white tabular-nums">
              Active Policies: <strong>{activePolicyCount}/{policies.length}</strong>
            </div>
            <div className="rounded-full bg-white text-[#3b2878] px-3.5 py-1.5 font-semibold tabular-nums">
              Audit Entries: {auditLogs.length}
            </div>
          </div>
        }
      />

      {/* Unified Sub-navigation Tabs */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl border border-slate-200/90 bg-white p-1.5 shadow-xs">
        <button
          type="button"
          onClick={() => setSubTab('monitoring')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-xl transition-all duration-150 cursor-pointer ${
            subTab === 'monitoring'
              ? 'bg-[#3b2878] text-white shadow-xs'
              : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
          }`}
        >
          <IconActivityHeartbeat className="h-3.5 w-3.5" stroke={2} />
          Agent &amp; LLM Telemetry
        </button>
        <button
          type="button"
          onClick={() => setSubTab('policies')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-xl transition-all duration-150 cursor-pointer ${
            subTab === 'policies'
              ? 'bg-[#3b2878] text-white shadow-xs'
              : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
          }`}
        >
          <IconAdjustmentsHorizontal className="h-3.5 w-3.5" stroke={2} />
          Lending Policies ({policies.length})
        </button>
        <button
          type="button"
          onClick={() => setSubTab('intel')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-xl transition-all duration-150 cursor-pointer ${
            subTab === 'intel'
              ? 'bg-[#3b2878] text-white shadow-xs'
              : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
          }`}
        >
          <IconWorld className="h-3.5 w-3.5" stroke={2} />
          Gov &amp; Private Policy Intel
        </button>
        <button
          type="button"
          onClick={() => setSubTab('audit')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-xl transition-all duration-150 cursor-pointer ${
            subTab === 'audit'
              ? 'bg-[#3b2878] text-white shadow-xs'
              : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
          }`}
        >
          <IconShieldLock className="h-3.5 w-3.5" stroke={2} />
          Audit Hash Chain
        </button>
      </div>

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError(null)} />}
      {notice && <AlertBanner variant="success" message={notice} onDismiss={() => setNotice(null)} />}

      {loading && !monitoring ? (
        <LoadingSkeleton rows={4} label="Loading governance telemetry..." />
      ) : (
        <>
          {/* 1. Telemetry Tab */}
          {subTab === 'monitoring' && (
            monitoring ? (
              <div className="space-y-5">
                <div className="grid grid-cols-[repeat(auto-fit,minmax(160px,1fr))] gap-3.5">
                  <KpiTile
                    label="Primary LLM (Ollama)"
                    value={monitoring.llm_primary_health?.model || 'N/A'}
                    hint={monitoring.llm_primary_health?.available ? 'Primary runtime online' : 'Deterministic fallback active'}
                    icon={<IconCpu className="h-4.5 w-4.5" stroke={1.75} />}
                    accent={monitoring.llm_primary_health?.available ? 'emerald' : 'amber'}
                  />
                  <KpiTile
                    label="Total Agent Runs"
                    value={monitoring.total_agent_runs ?? 0}
                    hint="Multi-agent underwriting executions"
                    icon={<IconPlayerPlay className="h-4.5 w-4.5" stroke={1.75} />}
                    accent="indigo"
                  />
                  <KpiTile
                    label="Avg Latency"
                    value={`${monitoring.avg_duration_ms ?? 0} ms`}
                    hint="Mean execution duration per run"
                    icon={<IconGauge className="h-4.5 w-4.5" stroke={1.75} />}
                    accent="sky"
                  />
                  <KpiTile
                    label="Total Tokens"
                    value={Number(monitoring.total_tokens ?? 0).toLocaleString('en-IN')}
                    hint="Cumulative model token usage"
                    icon={<IconHash className="h-4.5 w-4.5" stroke={1.75} />}
                    accent="slate"
                  />
                </div>

                {/* Visual Agent Execution Latency Chart */}
                {monitoring.recent_runs && monitoring.recent_runs.length > 0 && (
                  <SurfaceCard
                    eyebrow="Execution Latency"
                    title="Agent Run Duration Breakdown (ms)"
                    description="Latency per recent agent execution across primary and fallback providers."
                  >
                    {(() => {
                      const runs = monitoring.recent_runs.slice(0, 10);
                      const maxMs = Math.max(...runs.map((r: any) => Number(r.duration_ms || 0)), 1);
                      return (
                        <div className="space-y-2.5">
                          <div className="grid grid-cols-5 sm:grid-cols-10 gap-2 items-end h-32 border-b border-slate-100 pb-2">
                            {runs.map((r: any) => {
                              const ms = Number(r.duration_ms || 0);
                              const hPct = Math.max(12, Math.round((ms / maxMs) * 100));
                              const isPrimary = r.fallback_level === 'primary';
                              return (
                                <div key={r.run_id} className="flex flex-col items-center justify-end h-full">
                                  <span className="text-[10px] font-semibold text-slate-600 tabular-nums mb-1">
                                    {ms}ms
                                  </span>
                                  <div
                                    style={{ height: `${hPct}%` }}
                                    title={`${r.agent} (${r.model}) — ${ms} ms`}
                                    className={`w-full max-w-[28px] rounded-t-lg transition-all ${
                                      isPrimary ? 'bg-emerald-500' : 'bg-[#3b2878]'
                                    }`}
                                  />
                                </div>
                              );
                            })}
                          </div>
                          <div className="grid grid-cols-5 sm:grid-cols-10 gap-2 text-center text-[10px] text-slate-500">
                            {runs.map((r: any) => (
                              <span key={r.run_id} className="truncate" title={r.agent}>
                                {String(r.agent || '').replace(/_agent/g, '')}
                              </span>
                            ))}
                          </div>
                        </div>
                      );
                    })()}
                  </SurfaceCard>
                )}

                <SurfaceCard
                  flush
                  title="Recent Agent Executions"
                  description="Live log of agent orchestration runs, model providers, and execution latency."
                >
                  <div className="overflow-x-auto">
                    <table className="min-w-full text-xs">
                      <thead className="bg-stone-50 text-slate-500 border-b border-stone-200/80 uppercase text-[10px] tracking-wider">
                        <tr>
                          <th className="text-left py-2.5 px-4 font-semibold">Run ID</th>
                          <th className="text-left py-2.5 px-4 font-semibold">Case</th>
                          <th className="text-left py-2.5 px-4 font-semibold">Agent</th>
                          <th className="text-left py-2.5 px-4 font-semibold">Model / Provider</th>
                          <th className="text-left py-2.5 px-4 font-semibold">Status</th>
                          <th className="text-right py-2.5 px-4 font-semibold">Duration</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-100">
                        {!monitoring.recent_runs || monitoring.recent_runs.length === 0 ? (
                          <tr>
                            <td colSpan={6} className="p-6">
                              <EmptyState compact title="No recent agent executions" />
                            </td>
                          </tr>
                        ) : (
                          monitoring.recent_runs.map((r: any) => (
                            <tr key={r.run_id} className="hover:bg-stone-50/80">
                              <td className="py-2.5 px-4 font-mono text-[11px] text-slate-700">{r.run_id}</td>
                              <td className="py-2.5 px-4 font-mono text-[11px] font-semibold text-slate-900">{r.case_id}</td>
                              <td className="py-2.5 px-4 font-medium text-slate-800">{r.agent}</td>
                              <td className="py-2.5 px-4 font-mono text-[11px] text-slate-600">{r.model}</td>
                              <td className="py-2.5 px-4">
                                <StatusPill label={r.status} />
                              </td>
                              <td className="py-2.5 px-4 text-right tabular-nums font-medium text-slate-800">
                                {r.duration_ms} ms
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </SurfaceCard>
              </div>
            ) : (
              <EmptyState title="Telemetry data unavailable" />
            )
          )}

          {/* 2. Lending Policies Toggle Table */}
          {subTab === 'policies' && (
            <SurfaceCard
              flush
              title="Lending Policy Ruleset"
              description={
                role === 'admin'
                  ? 'Toggle active status for deterministic underwriting rules.'
                  : 'Read-only policy view (Admin role required to toggle policies).'
              }
              action={
                <StatusPill label={`${activePolicyCount} Active`} tone="success" />
              }
            >
              <div className="overflow-x-auto">
                <table className="min-w-full text-xs">
                  <thead className="bg-stone-50 text-slate-500 border-b border-stone-200/80 uppercase text-[10px] tracking-wider">
                    <tr>
                      <th className="text-left py-2.5 px-4 font-semibold">Policy ID</th>
                      <th className="text-left py-2.5 px-4 font-semibold">Category</th>
                      <th className="text-left py-2.5 px-4 font-semibold">Parameter</th>
                      <th className="text-left py-2.5 px-4 font-semibold">Rule</th>
                      <th className="text-left py-2.5 px-4 font-semibold">Severity</th>
                      <th className="text-right py-2.5 px-4 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {policies.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="p-6">
                          <EmptyState compact title="No lending policies configured" />
                        </td>
                      </tr>
                    ) : (
                      policies.map((p) => (
                        <tr key={p.policy_id} className="hover:bg-stone-50/80">
                          <td className="py-2.5 px-4 font-mono text-[11px] font-semibold text-slate-900">{p.policy_id}</td>
                          <td className="py-2.5 px-4 text-slate-600">{p.category}</td>
                          <td className="py-2.5 px-4 font-medium text-slate-800">{p.parameter}</td>
                          <td className="py-2.5 px-4 font-mono tabular-nums text-slate-700">
                            {p.operator} {p.threshold} {p.unit}
                          </td>
                          <td className="py-2.5 px-4">
                            <StatusPill label={p.severity} />
                          </td>
                          <td className="py-2.5 px-4 text-right">
                            <button
                              type="button"
                              disabled={role !== 'admin' || togglingId === p.policy_id}
                              onClick={() => handleTogglePolicy(p)}
                              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors ${
                                role === 'admin' ? 'cursor-pointer' : 'cursor-not-allowed opacity-75'
                              } ${
                                p.is_active
                                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100'
                                  : 'bg-stone-100 text-stone-600 border-stone-200 hover:bg-stone-200/70'
                              }`}
                            >
                              <span
                                className={`h-2 w-2 rounded-full ${
                                  p.is_active ? 'bg-emerald-500' : 'bg-stone-400'
                                }`}
                              />
                              {togglingId === p.policy_id ? 'Updating...' : p.is_active ? 'ACTIVE' : 'DISABLED'}
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </SurfaceCard>
          )}

          {/* 3. Gov & Private Policy Intel */}
          {subTab === 'intel' && (
            intel ? (
              <div className="space-y-5">
                <SurfaceCard
                  eyebrow="Macro &amp; Regulatory Context"
                  title="Government &amp; Public MSME Benchmarks"
                  icon={<IconWorld className="h-4.5 w-4.5" stroke={1.75} />}
                  action={
                    <StatusPill
                      label={intel.agno_runtime_available ? 'Agno Runtime Active' : 'Fallback Registry'}
                      tone={intel.agno_runtime_available ? 'success' : 'warning'}
                    />
                  }
                >
                  {!intel.public_india_context || intel.public_india_context.length === 0 ? (
                    <EmptyState compact title="No public MSME context indicators loaded" />
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {intel.public_india_context.map((c: any) => (
                        <div
                          key={c.indicator_id}
                          className="p-3.5 rounded-xl bg-stone-50/80 border border-stone-200 text-xs space-y-1"
                        >
                          <div className="flex items-baseline justify-between gap-2">
                            <span className="font-semibold text-slate-900">{c.indicator}</span>
                            <span className="font-semibold text-indigo-800 tabular-nums">
                              {Number(c.value).toLocaleString('en-IN')} {c.unit}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-600">
                            {c.source} ({c.reference_date}) — {c.use_limit}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </SurfaceCard>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  <SurfaceCard
                    title={`Government / Regulatory Reference Rules (${intel.gov_regulatory_policies?.length || 0})`}
                  >
                    {!intel.gov_regulatory_policies || intel.gov_regulatory_policies.length === 0 ? (
                      <EmptyState compact title="No regulatory rules available" />
                    ) : (
                      <div className="space-y-2">
                        {intel.gov_regulatory_policies.map((p: any) => (
                          <div
                            key={p.policy_id}
                            className="p-3 border border-stone-200 bg-stone-50/60 rounded-xl text-xs leading-relaxed"
                          >
                            <span className="font-mono font-semibold text-slate-900">{p.policy_id}</span>:{' '}
                            <span className="text-slate-700">{p.rule_text}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </SurfaceCard>

                  <SurfaceCard title="Public Data Sources (RBI, Udyam, MoSPI)">
                    {!intel.public_source_registry || intel.public_source_registry.length === 0 ? (
                      <EmptyState compact title="No public sources registered" />
                    ) : (
                      <div className="space-y-2">
                        {intel.public_source_registry.map((s: any) => (
                          <div
                            key={s.public_source_id}
                            className="p-3 border border-stone-200 bg-stone-50/60 rounded-xl text-xs space-y-0.5"
                          >
                            <div className="font-semibold text-slate-900">
                              {s.publisher} — {s.dataset}
                            </div>
                            <div className="text-[11px] text-slate-600">{s.crednexus_use}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </SurfaceCard>
                </div>
              </div>
            ) : (
              <EmptyState title="Policy intelligence unavailable" />
            )
          )}

          {/* 4. Audit Hash Chain Timeline */}
          {subTab === 'audit' && (
            <SurfaceCard
              eyebrow="Tamper-Evident Ledger"
              title="SHA-256 Audit Hash Chain Timeline"
              description="Chronological event trail linking actors, case IDs, and cryptographic hashes."
              icon={<IconShieldLock className="h-4.5 w-4.5" stroke={1.75} />}
            >
              {auditLogs.length === 0 ? (
                <EmptyState
                  compact
                  icon={<IconClock className="h-4 w-4" stroke={1.75} />}
                  title="No audit log entries recorded yet"
                />
              ) : (
                <div className="relative pl-6 space-y-3 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-px before:bg-stone-200">
                  {auditLogs.map((a) => (
                    <div
                      key={a.event_id}
                      className="relative rounded-xl border border-stone-200 bg-stone-50/70 p-3.5 text-xs hover:bg-white transition-colors"
                    >
                      <span
                        aria-hidden="true"
                        className="absolute -left-[19px] top-4 h-2.5 w-2.5 rounded-full bg-slate-900 ring-4 ring-white"
                      />
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-slate-900">{a.action}</span>
                          <span className="rounded-md bg-white border border-stone-200 px-2 py-0.5 font-mono text-[10px] text-slate-700">
                            {a.case_id}
                          </span>
                        </div>
                        <span className="font-mono text-[10px] text-slate-400">{a.event_id}</span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                        <span>
                          Actor: <strong className="text-slate-800">{a.actor_type}</strong> ({a.actor_id})
                        </span>
                        <span className="font-mono text-[10px] text-slate-500">
                          sha256: {a.event_hash?.slice(0, 24)}…
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </SurfaceCard>
          )}
        </>
      )}
    </div>
  );
};
