import React, { useState } from 'react';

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
  BORROWER: 'fill-slate-900 stroke-slate-900 text-white',
  APPLICATION: 'fill-blue-900 stroke-blue-900 text-white',
  DOCUMENT: 'fill-slate-100 stroke-slate-400 text-slate-800',
  FINANCIAL_METRICS: 'fill-indigo-50 stroke-indigo-400 text-indigo-950',
  FINDING: 'fill-amber-50 stroke-amber-500 text-amber-950',
  POLICY: 'fill-rose-50 stroke-rose-400 text-rose-950',
  LOAN_PROPOSAL: 'fill-emerald-50 stroke-emerald-500 text-emerald-950',
  OFFICER_DECISION: 'fill-slate-800 stroke-slate-900 text-white',
};

export const EvidenceGraphView: React.FC<{
  graph: { nodes: GraphNode[]; edges: GraphEdge[] } | null;
}> = ({ graph }) => {
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  if (!graph || graph.nodes.length === 0) {
    return (
      <div className="p-6 text-sm text-slate-500 border border-slate-200 rounded bg-white">
        Run Multi-Agent Underwriting to populate the Evidence Graph.
      </div>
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
        x: 40 + col * 210,
        y: 45 + idx * 72,
      };
    });
  });

  const maxRows = Math.max(...Object.values(colBuckets).map((b) => b.length), 3);
  const svgHeight = Math.max(340, maxRows * 75 + 40);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-600">
          Click any node to inspect its evidence lineage from source document to underwriting conclusion.
        </p>
        <span className="text-xs font-mono text-slate-500">
          {graph.nodes.length} nodes · {graph.edges.length} links
        </span>
      </div>

      <div className="border border-slate-200 rounded bg-white overflow-x-auto">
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
            return (
              <line
                key={i}
                x1={s.x + 170}
                y1={s.y + 22}
                x2={t.x}
                y2={t.y + 22}
                stroke="#cbd5e1"
                strokeWidth={1.5}
                markerEnd="url(#arrow)"
              />
            );
          })}
          {graph.nodes.map((n) => {
            const pos = positions[n.id];
            if (!pos) return null;
            const isDark = n.type === 'BORROWER' || n.type === 'APPLICATION' || n.type === 'OFFICER_DECISION';
            return (
              <g
                key={n.id}
                transform={`translate(${pos.x}, ${pos.y})`}
                onClick={() => setSelectedNode(n)}
                className="cursor-pointer"
              >
                <rect
                  width={170}
                  height={44}
                  rx={5}
                  className={TYPE_STYLE[n.type] || 'fill-slate-50 stroke-slate-300'}
                  strokeWidth={selectedNode?.id === n.id ? 2.5 : 1.2}
                />
                <text
                  x={8}
                  y={16}
                  fontSize={9}
                  fontWeight={600}
                  fill={isDark ? '#cbd5e1' : '#64748b'}
                >
                  {n.type}
                </text>
                <text
                  x={8}
                  y={32}
                  fontSize={10.5}
                  fontWeight={500}
                  fill={isDark ? '#ffffff' : '#0f172a'}
                >
                  {n.label.length > 24 ? `${n.label.slice(0, 23)}…` : n.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {selectedNode && (
        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
          <div className="font-semibold text-slate-900">
            [{selectedNode.type}] {selectedNode.id}
          </div>
          <div className="text-slate-700 mt-1">{selectedNode.label}</div>
        </div>
      )}
    </div>
  );
};
