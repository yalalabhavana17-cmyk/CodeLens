import { useMemo, useState } from "react";

function truncateLabel(text, max = 22) {
  const str = String(text || "");
  return str.length > max ? `${str.slice(0, max - 1)}…` : str;
}

function parseCalleeFromReason(reason) {
  // Matches backend format: "<caller> calls <callee>."
  const match = /\bcalls\s+([^\s.]+(?:\.[^\s.]+)*)\.?$/i.exec(String(reason || "").trim());
  return match ? match[1] : null;
}

export default function ImpactGraph({ impactReport }) {
  const [selectedId, setSelectedId] = useState("target");
  const [zoom, setZoom] = useState(1);

  const graph = useMemo(() => {
    const report = impactReport?.impact_report || {};
    const targetName = impactReport?.target_function || report.target_function || "target";
    const targetDefs = report.target_definitions || [];
    const affected = report.affected_components || [];

    const direct = affected.filter((item) => item.relationship === "direct_caller");
    const indirect = affected.filter((item) => item.relationship !== "direct_caller");

    const colWidth = 350;
    const nodeW = 256;
    const nodeH = 84;
    const rowGap = 30;
    const padX = 48;
    const padY = 52;

    const hasIndirect = indirect.length > 0;
    const hasDirect = direct.length > 0;

    const maxRows = Math.max(1, direct.length, indirect.length);
    const svgHeight = Math.max(340, padY * 2 + maxRows * (nodeH + rowGap) - rowGap);
    const colCount = hasIndirect ? 3 : hasDirect ? 2 : 1;
    const svgWidth = Math.max(760, padX * 2 + (colCount - 1) * colWidth + nodeW);

    const spanWidth = padX * 2 + (colCount - 1) * colWidth + nodeW;
    const offsetX = Math.max(0, (svgWidth - spanWidth) / 2);

    const targetCol = colCount - 1;
    const directCol = hasIndirect ? 1 : 0;
    const indirectCol = 0;

    const nodes = [];
    const nodeByQualified = new Map();

    const targetY = svgHeight / 2 - nodeH / 2;
    const targetNode = {
      id: "target",
      role: "target",
      label: targetName,
      sublabel: targetDefs[0]
        ? `${targetDefs[0].file}:${targetDefs[0].line}`
        : report.found
          ? "Target definition"
          : "Not found",
      x: padX + offsetX + targetCol * colWidth,
      y: targetY,
      raw: {
        qualified_name: targetName,
        definitions: targetDefs,
        relationship: "target_function",
      },
    };
    nodes.push(targetNode);
    nodeByQualified.set(targetName, targetNode);
    for (const def of targetDefs) {
      if (def.qualified_name) nodeByQualified.set(def.qualified_name, targetNode);
      if (def.name) nodeByQualified.set(def.name, targetNode);
    }

    const layoutColumn = (items, colIdx, role) => {
      const totalH = items.length * nodeH + Math.max(0, items.length - 1) * rowGap;
      const startY = (svgHeight - totalH) / 2;

      items.forEach((item, idx) => {
        const id = `${role}-${item.file}-${item.function}-${item.definition_line}-${idx}`;
        const qname = item.qualified_name || item.function;
        const node = {
          id,
          role,
          label: qname,
          sublabel: `${item.file}:L${item.definition_line || item.call_line || "?"}`,
          x: padX + offsetX + colIdx * colWidth,
          y: startY + idx * (nodeH + rowGap),
          raw: item,
        };
        nodes.push(node);
        if (!nodeByQualified.has(qname)) {
          nodeByQualified.set(qname, node);
        }
        if (item.function && !nodeByQualified.has(item.function)) {
          nodeByQualified.set(item.function, node);
        }
      });
    };

    layoutColumn(direct, directCol, "direct");
    layoutColumn(indirect, indirectCol, "indirect");

    const edges = [];
    for (const node of nodes) {
      if (node.role === "target") continue;
      if (node.role === "direct") {
        edges.push({
          id: `edge-${node.id}-target`,
          from: node,
          to: targetNode,
          callLine: node.raw.call_line,
          role: "direct",
        });
      } else {
        const calleeName = parseCalleeFromReason(node.raw.reason);
        const dest =
          (calleeName && nodeByQualified.get(calleeName)) ||
          nodes.find((n) => n.role === "direct") ||
          targetNode;
        edges.push({
          id: `edge-${node.id}-${dest.id}`,
          from: node,
          to: dest,
          callLine: node.raw.call_line,
          role: "indirect",
        });
      }
    }

    return { nodes, edges, svgWidth, svgHeight, nodeW, nodeH };
  }, [impactReport]);

  const activeNode =
    graph.nodes.find((n) => n.id === selectedId) || graph.nodes[0] || null;

  return (
    <div className="impact-graph-card">
      <div className="impact-graph-toolbar">
        <div className="impact-graph-legend">
          <span className="legend-pill legend-indirect">
            <i /> Indirect caller
          </span>
          <span className="legend-pill legend-direct">
            <i /> Direct caller
          </span>
          <span className="legend-pill legend-target">
            <i /> Target function
          </span>
        </div>
        <div className="impact-graph-controls">
          <button
            type="button"
            className="btn-ghost btn-sm"
            onClick={() => setZoom((z) => Math.max(0.65, Number((z - 0.15).toFixed(2))))}
          >
            −
          </button>
          <span className="zoom-readout">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            className="btn-ghost btn-sm"
            onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.15).toFixed(2))))}
          >
            +
          </button>
          <button
            type="button"
            className="btn-ghost btn-sm"
            onClick={() => setZoom(1)}
          >
            Reset
          </button>
        </div>
      </div>

      <div className="impact-graph-viewport">
        <svg
          width={graph.svgWidth * zoom}
          height={graph.svgHeight * zoom}
          viewBox={`0 0 ${graph.svgWidth} ${graph.svgHeight}`}
          className="impact-graph-svg"
          role="img"
          aria-label="Dependency and change impact graph"
        >
          <defs>
            <marker
              id="arrow-direct"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M0,1 L7,4 L0,7 Z" fill="#3fb950" />
            </marker>
            <marker
              id="arrow-indirect"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M0,1 L7,4 L0,7 Z" fill="#d29922" />
            </marker>
          </defs>

          {graph.edges.map((edge) => {
            const x1 = edge.from.x + graph.nodeW;
            const y1 = edge.from.y + graph.nodeH / 2;
            const x2 = edge.to.x;
            const y2 = edge.to.y + graph.nodeH / 2;
            const midX = (x1 + x2) / 2;
            const isHighlighted =
              activeNode && (activeNode.id === edge.from.id || activeNode.id === edge.to.id);
            const pathD = `M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`;

            return (
              <g key={edge.id}>
                <path
                  d={pathD}
                  fill="none"
                  stroke={edge.role === "direct" ? "#3fb950" : "#d29922"}
                  strokeWidth={isHighlighted ? 2.2 : 1.4}
                  strokeOpacity={isHighlighted ? 0.95 : 0.45}
                  strokeDasharray={edge.role === "indirect" ? "5 4" : undefined}
                  markerEnd={
                    edge.role === "direct" ? "url(#arrow-direct)" : "url(#arrow-indirect)"
                  }
                />
                {edge.callLine ? (
                  <g transform={`translate(${midX}, ${(y1 + y2) / 2 - 11})`}>
                    <rect
                      x="-22"
                      y="-10"
                      width="44"
                      height="20"
                      rx="5"
                      fill="#121826"
                      stroke="#34425c"
                    />
                    <text
                      textAnchor="middle"
                      dominantBaseline="central"
                      fontSize="12"
                      fill="#b2becf"
                      fontFamily="var(--mono)"
                    >
                      L{edge.callLine}
                    </text>
                  </g>
                ) : null}
              </g>
            );
          })}

          {graph.nodes.map((node) => {
            const selected = activeNode?.id === node.id;
            const colors =
              node.role === "target"
                ? { fill: "#132238", stroke: selected ? "#58a6ff" : "#2f578c", text: "#79c0ff" }
                : node.role === "direct"
                  ? { fill: "#12261e", stroke: selected ? "#3fb950" : "#28593f", text: "#56d364" }
                  : { fill: "#261f12", stroke: selected ? "#d29922" : "#61491b", text: "#e3b341" };

            return (
              <g
                key={node.id}
                transform={`translate(${node.x}, ${node.y})`}
                className="graph-node"
                onClick={() => setSelectedId(node.id)}
              >
                <rect
                  width={graph.nodeW}
                  height={graph.nodeH}
                  rx="10"
                  fill={colors.fill}
                  stroke={colors.stroke}
                  strokeWidth={selected ? 2.25 : 1.5}
                />
                <text
                  x="16"
                  y="33"
                  fontSize="15"
                  fontWeight="600"
                  fill="#f1f5f9"
                  fontFamily="var(--mono)"
                >
                  {truncateLabel(node.label, 24)}
                </text>
                <text
                  x="16"
                  y="58"
                  fontSize="13"
                  fill={colors.text}
                  fontFamily="var(--mono)"
                >
                  {truncateLabel(node.sublabel, 28)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {activeNode && (
        <div className="graph-inspector">
          <div className="graph-inspector-meta">
            <span className={`pill pill-${activeNode.role}`}>
              {activeNode.role === "target"
                ? "Target Function"
                : activeNode.role === "direct"
                  ? "Direct Caller"
                  : "Indirect Caller"}
            </span>
            <code className="mono-strong">{activeNode.label}</code>
            <span className="muted-inline">{activeNode.sublabel}</span>
          </div>
          {activeNode.raw?.reason ? (
            <p className="graph-inspector-reason">{activeNode.raw.reason}</p>
          ) : (
            <p className="graph-inspector-reason">
              {impactReport?.impact_report?.affected_count
                ? `Modifying ${activeNode.label} affects ${impactReport.impact_report.affected_count} caller(s).`
                : "No callers detected for this target in the static dependency graph."}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
