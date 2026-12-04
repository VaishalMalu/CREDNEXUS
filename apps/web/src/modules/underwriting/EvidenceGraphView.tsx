import React, { useState } from 'react';
import { IconGitFork } from '@tabler/icons-react';
import { EmptyState, StatusPill, SurfaceCard } from '../../components';

interface GraphNode {
  id: string;
  type: string;
  label: string;
  severity?: string;
}

interface GraphEdge {
  source: string;
  target: string;
  label: string;
}

const TYPE_COLUMN: Record<string, number> = {
  BORROWER: 0,
  APPLICATION: 1,
  DOCUMENT: 2,
  FINANCIAL_METRICS: 2,
  FINDING: 3,
  POLICY: 3,
  LOAN_PROPOSAL: 4,
  OFFICER_DECISION: 5,
};

const TYPE_STYLE: Record<string, string> = {
  BORROWER: 'fill-slate-900 stroke-slate-900',
  APPLICATION: 'fill-indigo-900 stroke-indigo-900',
  DOCUMENT: 'fill-stone-50 stroke-stone-300',
  FINANCIAL_METRICS: 'fill-sky-50 stroke-sky-300',
  FINDING: 'fill-amber-50 stroke-amber-400',
  POLICY: 'fill-rose-50 stroke-rose-300',
  LOAN_PROPOSAL: 'fill-emerald-50 stroke-emerald-400',
  OFFICER_DECISION: 'fill-slate-800 stroke-slate-900',
};

const LEGEND_ITEMS = [
  { type: 'BORROWER', label: 'Borrower' },
  { type: 'APPLICATION', label: 'Application' },
  { type: 'DOCUMENT', label: 'Documents' },
  { type: 'FINANCIAL_METRICS', label: 'Financials' },
  { type: 'FINDING', label: 'Findings' },
  { type: 'POLICY', label: 'Policy Rules' },
  { type: 'LOAN_PROPOSAL', label: 'Proposal' },
  { type: 'OFFICER_DECISION', label: 'Officer Decision' },
];

export const EvidenceGraphView: React.FC<{
  graph: { nodes: GraphNode[]; edges: GraphEdge[] } | null;
}> = ({ graph }) => {
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  if (!graph || graph.nodes.length === 0) {
    return (
      <EmptyState
        icon={<IconGitFork className="h-5 w-5" stroke={1.75} />}
        title="Evidence graph not populated yet"
        description="Run Multi-Agent Underwriting above to map documents, financial metrics, policy checks, and findings into an inspectable lineage graph."
      />
    );
  }

  const colBuckets: Record<number, GraphNode[]> = {};
  graph.nodes.forEach((n) => {
    const col = TYPE_COLUMN[n.type] ?? 2;
    colBuckets[col] = colBuckets[col] || [];
    colBuckets[col].push(n);
  });

  const positions: Record<string, { x: number; y: number }> = {};
  Object.entries(colBuckets).forEach(([colStr, nodes]) => {
    const col = Number(colStr);
    nodes.forEach((n, idx) => {
      positions[n.id] = {
        x: 32 + col * 208,
        y: 36 + idx * 74,
      };
    });
  });

  const maxRows = Math.max(...Object.values(colBuckets).map((b) => b.length), 3);
  const svgHeight = Math.max(340, maxRows * 76 + 36);

  const relatedEdges = selectedNode
    ? graph.edges.filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
    : [];

  return (
    <div className="space-y-4">
      <SurfaceCard
        eyebrow="Explainability Lineage"
        title="Evidence-to-Decision Graph"
        description="Click any node to inspect upstream sources and downstream underwriting links."
        icon={<IconGitFork className="h-4.5 w-4.5" stroke={1.75} />}
        action={
          <span className="rounded-full border border-stone-200 bg-stone-50 px-3 py-1 text-[11px] font-mono text-slate-600 tabular-nums">
            {graph.nodes.length} nodes · {graph.edges.length} links
          </span>
        }
        flush
      >
        {/* Legend */}
        <div className="flex flex-wrap items-center gap-2 px-5 py-2.5 border-b border-stone-100 bg-stone-50/60">
          {LEGEND_ITEMS.map((item) => (
            <span
              key={item.type}
              className="inline-flex items-center gap-1.5 rounded-full bg-white border border-stone-200 px-2.5 py-0.5 text-[10px] font-medium text-slate-600"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  item.type === 'BORROWER' || item.type === 'OFFICER_DECISION'
                    ? 'bg-slate-900'
                    : item.type === 'APPLICATION'
                    ? 'bg-indigo-800'
                    : item.type === 'FINANCIAL_METRICS'
                    ? 'bg-sky-500'
                    : item.type === 'FINDING'
                    ? 'bg-amber-500'
                    : item.type === 'POLICY'
                    ? 'bg-rose-500'
                    : item.type === 'LOAN_PROPOSAL'
                    ? 'bg-emerald-500'
                    : 'bg-stone-400'
                }`}
              />
              {item.label}
            </span>
          ))}
        </div>

        <div className="overflow-x-auto bg-white p-2">
          <svg width={1280} height={svgHeight} className="block">
            <defs>
              <marker id="arrow" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
                <polygon points="0 0, 8 3, 0 6" fill="#94a3b8" />
              </marker>
            </defs>
            {graph.edges.map((e, i) => {
              const s = positions[e.source];
              const t = positions[e.target];
              if (!s || !t) return null;
              const isHighlighted =
                selectedNode && (e.source === selectedNode.id || e.target === selectedNode.id);
              const x1 = s.x + 174;
              const y1 = s.y + 24;
              const x2 = t.x;
              const y2 = t.y + 24;
              const midX = (x1 + x2) / 2;
              return (
                <path
                  key={i}
                  d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                  fill="none"
                  stroke={isHighlighted ? '#0f172a' : '#cbd5e1'}
                  strokeWidth={isHighlighted ? 2 : 1.35}
                  markerEnd="url(#arrow)"
                />
              );
            })}
            {graph.nodes.map((n) => {
              const pos = positions[n.id];
              if (!pos) return null;
              const isDark =
                n.type === 'BORROWER' || n.type === 'APPLICATION' || n.type === 'OFFICER_DECISION';
              const isSelected = selectedNode?.id === n.id;
              return (
                <g
                  key={n.id}
                  transform={`translate(${pos.x}, ${pos.y})`}
                  onClick={() => setSelectedNode(n)}
                  className="cursor-pointer"
                >
                  <rect
                    width={174}
                    height={48}
                    rx={10}
                    className={TYPE_STYLE[n.type] || 'fill-stone-50 stroke-stone-300'}
                    strokeWidth={isSelected ? 2.5 : 1.25}
                  />
                  <text
                    x={10}
                    y={17}
                    fontSize={8.5}
                    fontWeight={600}
                    fill={isDark ? '#cbd5e1' : '#64748b'}
                  >
                    {n.type}
                  </text>
                  <text
                    x={10}
                    y={34}
                    fontSize={10.5}
                    fontWeight={600}
                    fill={isDark ? '#ffffff' : '#0f172a'}
                  >
                    {n.label.length > 23 ? `${n.label.slice(0, 22)}…` : n.label}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </SurfaceCard>

      {selectedNode && (
        <SurfaceCard
          eyebrow="Node Inspector"
          title={selectedNode.label}
          action={<StatusPill label={selectedNode.type} />}
        >
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-3 text-slate-600">
              <span>
                Node ID: <strong className="font-mono text-slate-900">{selectedNode.id}</strong>
              </span>
              {selectedNode.severity && (
                <span>
                  Severity: <StatusPill label={selectedNode.severity} />
                </span>
              )}
            </div>
            {relatedEdges.length > 0 && (
              <div className="pt-2 border-t border-stone-100">
                <div className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1.5">
                  Connected Lineage ({relatedEdges.length})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {relatedEdges.map((edge, idx) => (
                    <span
                      key={idx}
                      className="rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] font-mono text-slate-700"
                    >
                      {edge.source} —[{edge.label}]→ {edge.target}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </SurfaceCard>
      )}
    </div>
  );
};
