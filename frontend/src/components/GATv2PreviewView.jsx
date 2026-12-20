import { useState } from "react";
import FileDropzone from "./FileDropzone";
const GRAPH_NODE_WIDTH = 196;
const GRAPH_NODE_HEIGHT = 72;
const GRAPH_COLUMN_GAP = 104;
const GRAPH_ROW_GAP = 84;

function DependencyGraph({ nodes, edges, targetId }) {
  const [selectedNodeId, setSelectedNodeId] = useState(targetId);
  const columns = Math.min(3, Math.max(1, nodes.length));
  const positions = new Map(nodes.map((node, index) => [
    node.id,
    {
      x: 28 + (index % 3) * (GRAPH_NODE_WIDTH + GRAPH_COLUMN_GAP),
      y: 30 + Math.floor(index / 3) * (GRAPH_NODE_HEIGHT + GRAPH_ROW_GAP),
    },
  ]));
  const width = 56 + columns * GRAPH_NODE_WIDTH + (columns - 1) * GRAPH_COLUMN_GAP;
  const rows = Math.ceil(nodes.length / 3);
  const height = 60 + rows * GRAPH_NODE_HEIGHT + Math.max(0, rows - 1) * GRAPH_ROW_GAP;
  const selectedNode = nodes.find((node) => node.id === selectedNodeId);

  function edgePath(edge) {
    const source = positions.get(edge.source);
    const target = positions.get(edge.target);
    if (!source || !target) return null;
    const sx = source.x + GRAPH_NODE_WIDTH / 2;
    const sy = source.y + GRAPH_NODE_HEIGHT / 2;
    const tx = target.x + GRAPH_NODE_WIDTH / 2;
    const ty = target.y + GRAPH_NODE_HEIGHT / 2;
    const dx = tx - sx;
    const dy = ty - sy;
    const length = Math.sqrt(dx * dx + dy * dy) || 1;
    const ux = dx / length;
    const uy = dy / length;
    const sourceScale = Math.min(
      GRAPH_NODE_WIDTH / 2 / Math.max(Math.abs(ux), 0.0001),
      GRAPH_NODE_HEIGHT / 2 / Math.max(Math.abs(uy), 0.0001)
    );
    const targetScale = sourceScale;
    const startX = sx + ux * sourceScale;
    const startY = sy + uy * sourceScale;
    const endX = tx - ux * targetScale;
    const endY = ty - uy * targetScale;
    const bend = Math.max(24, Math.abs(dx) * 0.28);
    const direction = dx >= 0 ? 1 : -1;
    return `M ${startX} ${startY} C ${startX + direction * bend} ${startY}, ${endX - direction * bend} ${endY}, ${endX} ${endY}`;
  }

  return (
    <div className="dependency-graph-layout">
      <div className="dependency-graph-scroll">
        <svg
          className="dependency-graph-svg"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`Function dependency graph with ${nodes.length} functions and ${edges.length} resolved calls`}
          style={{ minWidth: width, minHeight: height }}
        >
          <defs>
            <marker id="dependency-arrow" markerWidth="9" markerHeight="9" refX="7" refY="4" orient="auto" markerUnits="strokeWidth">
              <path d="M0,0 L8,4 L0,8 z" fill="#7c8da5" />
            </marker>
          </defs>
          {edges.map((edge, index) => {
            const path = edgePath(edge);
            return path ? (
              <path
                key={`${edge.source}-${edge.target}-${index}`}
                d={path}
                fill="none"
                stroke="#8292a8"
                strokeWidth="2"
                opacity="0.82"
                markerEnd="url(#dependency-arrow)"
              />
            ) : null;
          })}
          {nodes.map((node) => {
            const point = positions.get(node.id);
            const isTarget = node.id === targetId;
            const isSelected = node.id === selectedNodeId;
            return (
              <g
                key={node.id}
                transform={`translate(${point.x}, ${point.y})`}
                role="button"
                tabIndex="0"
                aria-label={`${node.qualified_name}, ${node.file}, line ${node.line}`}
                onClick={() => setSelectedNodeId(node.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    setSelectedNodeId(node.id);
                  }
                }}
                style={{ cursor: "pointer", outline: "none" }}
              >
                <rect
                  width={GRAPH_NODE_WIDTH}
                  height={GRAPH_NODE_HEIGHT}
                  rx="12"
                  fill={isTarget ? "rgba(59,130,246,0.16)" : "var(--panel-raised, #202b3b)"}
                  stroke={isTarget ? "#3b82f6" : isSelected ? "#94a3b8" : "var(--border, #465367)"}
                  strokeWidth={isTarget || isSelected ? "2.5" : "1.2"}
                />
                <text x="13" y="25" fill="var(--text-primary, #f1f5f9)" fontSize="12" fontWeight="650">
                  {node.qualified_name.length > 25 ? `${node.qualified_name.slice(0, 22)}…` : node.qualified_name}
                </text>
                <text x="13" y="44" fill="var(--text-secondary, #aab7c8)" fontSize="10">
                  {node.file.length > 27 ? `…${node.file.slice(-24)}` : node.file}
                </text>
                <text x="13" y="60" fill="var(--text-secondary, #aab7c8)" fontSize="10">
                  Line {node.line}{isTarget ? " · TARGET" : ""}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <div className="dependency-graph-legend">
        <span><i className="dependency-legend-target" /> Changed target</span>
        <span><i className="dependency-legend-node" /> Function</span>
        <span>Arrow: caller → callee</span>
      </div>
      {selectedNode && (
        <div className="dependency-node-details">
          <strong>{selectedNode.qualified_name}</strong>
          <span>{selectedNode.file} · line {selectedNode.line}</span>
          <span>Fan-in: {selectedNode.fan_in} · Fan-out: {selectedNode.fan_out}</span>
          {selectedNode.id !== targetId && <span className="muted-copy">Selected function (not the changed target)</span>}
        </div>
      )}
      {edges.length === 0 && (
        <p className="muted-copy">No resolved function-call edges were found in this repository.</p>
      )}
    </div>
  );
}


const API_BASE_URL = "http://127.0.0.1:8000";

async function readError(response) {
  const body = await response.text();
  try {
    const parsed = body ? JSON.parse(body) : {};
    return typeof parsed.detail === "string"
      ? parsed.detail
      : JSON.stringify(parsed.detail || parsed);
  } catch {
    return body || "GATv2 preview failed.";
  }
}

export default function GATv2PreviewView({ file, onSelectFile }) {
  const [target, setTarget] = useState("calculate_total");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function runPreview(event) {
    event.preventDefault();
    if (!file) {
      setError("Select a repository ZIP file first.");
      return;
    }
    if (!target.trim()) {
      setError("Enter a target function name.");
      return;
    }

    const body = new FormData();
    body.append("file", file);
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const query = new URLSearchParams({ target_function: target.trim() });
      const response = await fetch(
        `${API_BASE_URL}/analyze-gatv2-preview?${query.toString()}`,
        { method: "POST", body }
      );
      if (!response.ok) throw new Error(await readError(response));
      setResult(await response.json());
    } catch (err) {
      setError(err.message || "Could not connect to the CodeLens backend.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="view-stack">
      <section className="panel control-bar-panel">
        <div className="panel-title-group">
          <span className="eyebrow">GRAPH NEURAL NETWORK · EXPERIMENTAL</span>
          <h2>GATv2 Graph Pipeline</h2>
          <p className="muted-copy">
            Build a function dependency graph from AST-resolved calls, extract
            12 numeric features per function, convert the graph to PyTorch
            Geometric tensors, and execute a GATv2 forward pass.
          </p>
        </div>
        <form className="agent-form-stack" onSubmit={runPreview}>
          <FileDropzone
            file={file}
            onFileSelect={onSelectFile}
            label="Repository ZIP"
            compact
          />
          <div>
            <label className="field-label" htmlFor="gat-target-function">
              Changed target function
            </label>
            <input
              id="gat-target-function"
              className="text-input"
              value={target}
              onChange={(event) => setTarget(event.target.value)}
              placeholder="e.g. calculate_total or Order.calculate_total"
            />
          </div>
          <div className="agent-form-footer">
            <p className="muted-copy">
              This preview uses fresh, untrained weights. It demonstrates
              integration only—not an impact prediction.
            </p>
            <button className="btn-primary" type="submit" disabled={!file || loading}>
              {loading ? "Running GATv2..." : "Build Graph & Run GATv2"}
            </button>
          </div>
        </form>
        {error && <p className="alert-error" role="alert">{error}</p>}
        {loading && (
          <div className="agent-progress-bar" role="status">
            <span className="spinner-dot" />
            <span>Building graph, extracting features, and running GATv2...</span>
          </div>
        )}
      </section>

      {result && (
        <>
          <section className="metrics-strip">
            <div className="metric-pill">
              <span>Function Nodes</span>
              <strong>{result.graph.node_count}</strong>
            </div>
            <div className="metric-pill">
              <span>Resolved Calls</span>
              <strong>{result.graph.resolved_call_edge_count}</strong>
            </div>
            <div className="metric-pill">
              <span>Node Features</span>
              <strong>{result.features.count}</strong>
            </div>
            <div className="metric-pill">
              <span>Candidate Pairs</span>
              <strong>{result.model.candidate_pairs_processed}</strong>
            </div>
          </section>

          <section className="panel">
            <div className="panel-header-row">
              <div>
                <span className="eyebrow">FUNCTION DEPENDENCY GRAPH</span>
                <h3>AST-resolved function calls</h3>
                <p className="muted-copy">Select a node to inspect its source location and call connectivity. Arrows point from caller to callee.</p>
              </div>
              <span className="badge badge-amber">Static graph evidence</span>
            </div>
            <DependencyGraph
              nodes={result.graph.nodes}
              edges={result.graph.edges}
              targetId={result.target.node_id}
            />
          </section>

          <section className="panel">
            <div className="panel-header-row">
              <div>
                <span className="eyebrow">TARGET NODE</span>
                <h3>{result.target.qualified_name}</h3>
                <p className="muted-copy">{result.target.file} · line {result.target.line}</p>
              </div>
              <span className="badge badge-amber">Untrained preview</span>
            </div>
            <div className="metrics-strip">
              <div className="metric-pill">
                <span>Architecture</span>
                <strong>{result.model.architecture}</strong>
              </div>
              <div className="metric-pill">
                <span>Attention Heads</span>
                <strong>{result.model.attention_heads}</strong>
              </div>
              <div className="metric-pill">
                <span>Embedding Size</span>
                <strong>{result.model.embedding_dimension}</strong>
              </div>
              <div className="metric-pill">
                <span>Forward Pass</span>
                <strong>{result.model.forward_pass_completed ? "Completed" : "Failed"}</strong>
              </div>
            </div>
            <details className="evidence-drawer" open>
              <summary>12 extracted node features</summary>
              <div className="evidence-drawer-body">
                <div className="quick-chips">
                  {result.features.names.map((name) => (
                    <span className="meta-chip" key={name}>{name}</span>
                  ))}
                </div>
              </div>
            </details>
            <details className="evidence-drawer">
              <summary>Graph construction statistics</summary>
              <div className="evidence-drawer-body">
                <pre className="code-block">{JSON.stringify(result.graph, null, 2)}</pre>
              </div>
            </details>
            <div className="alert-error" style={{ borderColor: "var(--amber-border)", background: "var(--amber-muted)", color: "var(--text-primary)" }}>
              <strong>Research integrity notice:</strong> {result.model.notice}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
