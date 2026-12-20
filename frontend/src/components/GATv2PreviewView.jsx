import { useState } from "react";
import FileDropzone from "./FileDropzone";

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
