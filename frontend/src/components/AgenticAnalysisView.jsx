import { DataValue } from "./DataInspector";
import FileDropzone from "./FileDropzone";
import MarkdownRenderer from "./MarkdownRenderer";
import {
  BotIcon,
  CheckCircleIcon,
  TerminalIcon,
} from "./Icons";

const TOOL_METADATA = {
  inspect_repository: {
    label: "Inspect Repository",
    role: "AST Structure",
    description: "Lists Python files, functions, classes, and module imports.",
  },
  inspect_change_impact: {
    label: "Inspect Change Impact",
    role: "Static Graph",
    description: "Traces direct and indirect callers of the target function.",
  },
  search_codebase: {
    label: "Search Codebase",
    role: "TF-IDF RAG",
    description: "Retrieves top relevant AST code chunks and line numbers.",
  },
  create_impact_report: {
    label: "Create Impact Report",
    role: "Static + RAG Bundle",
    description:
      "Assembles static impact, extracted source definitions, call sites, and RAG chunks.",
  },
};

const EXAMPLE_GOALS = [
  {
    label: "Change impact",
    prompt: "What happens if calculate_total is modified?",
  },
  {
    label: "Find code usage",
    prompt: "Where is calculate_total defined and how is it used?",
  },
  {
    label: "Inspect dependencies",
    prompt: "Inspect the repository and identify important dependencies.",
  },
];


function QuickImpactReport({ report }) {
  if (!report) return null;
  const target = report.target || {};
  const renderCallers = (title, callers) => (
    <section className="quick-report-section">
      <h4>{title} <span className="quick-count">{callers.length}</span></h4>
      {callers.length ? (
        <div className="quick-caller-list">
          {callers.map((caller, index) => (
            <div className="quick-caller-item" key={`${caller.file}-${caller.call_line}-${index}`}>
              <div>
                <strong>{caller.qualified_name || caller.function}</strong>
                <small>{caller.file}</small>
              </div>
              <code>Call line {caller.call_line ?? "—"}</code>
            </div>
          ))}
        </div>
      ) : <p className="quick-empty">No callers of this type were resolved.</p>}
    </section>
  );

  return (
    <div className="quick-impact-report">
      <section className="quick-target-card">
        <span className="eyebrow">TARGET FUNCTION</span>
        <h3>{target.qualified_name || target.name || "Target not resolved"}</h3>
        {target.signature && <code className="quick-signature">{target.signature}</code>}
        <p>{target.file || "File unavailable"}{target.line ? ` · Line ${target.line}` : ""}</p>
      </section>

      <section className="quick-report-section">
        <h4>Impact Summary</h4>
        <p>{report.summary || "No summary was generated."}</p>
        <div className="quick-impact-stats">
          <span><strong>{report.direct_callers?.length ?? 0}</strong> Direct callers</span>
          <span><strong>{report.indirect_callers?.length ?? 0}</strong> Indirect callers</span>
          <span><strong>{report.affected_count ?? 0}</strong> Total affected</span>
        </div>
      </section>

      {renderCallers("Direct Callers", report.direct_callers || [])}
      {renderCallers("Indirect Callers", report.indirect_callers || [])}

      {!!report.dependency_edges?.length && (
        <section className="quick-report-section">
          <h4>Dependency Evidence</h4>
          <div className="quick-edge-list">
            {report.dependency_edges.map((edge, index) => (
              <div className="quick-edge-item" key={`${edge.caller}-${edge.call_line}-${index}`}>
                <code>{edge.caller}</code>
                <span>calls</span>
                <code>{edge.callee}</code>
                <small>{edge.caller_file} · line {edge.call_line ?? "—"}</small>
              </div>
            ))}
          </div>
        </section>
      )}

      {!!report.risk_indicators?.length && (
        <section className="quick-report-section">
          <h4>What to Verify</h4>
          <ul>{report.risk_indicators.map((risk, index) => <li key={index}>{risk}</li>)}</ul>
        </section>
      )}

      {!!report.limitations?.length && (
        <section className="quick-report-section quick-limitations">
          <h4>Static Analysis Limitations</h4>
          <ul>{report.limitations.map((item, index) => <li key={index}>{item}</li>)}</ul>
        </section>
      )}
    </div>
  );
}

export default function AgenticAnalysisView({
  file,
  onSelectFile,
  requestText,
  onRequestChange,
  agentResult,
  loading,
  error,
  onRunAgent,
  mode = "quick",
  onModeChange,
}) {
  const toolsUsed = Array.isArray(agentResult?.tools_used)
    ? agentResult.tools_used
    : [];

  return (
    <div className="view-stack">
      <section className="panel control-bar-panel">
        <div className="panel-title-group">
          <h2>Agentic Codebase Analysis</h2>
          <p className="muted-copy">
            {mode === "quick"
              ? "Trace function dependencies quickly with static analysis and inspect the exact call-site evidence."
              : "Give the CodeLens agent an analysis goal. It selects bounded AST and RAG tools and synthesizes an evidence-backed response."}
          </p>
        </div>

        <form
          className="agent-form-stack"
          onSubmit={(e) => {
            e.preventDefault();
            onRunAgent();
          }}
        >
          <FileDropzone
            file={file}
            onFileSelect={onSelectFile}
            label="Repository ZIP"
            compact
          />

          <div className="agent-mode-selector">
            <span className="field-label">Analysis Mode</span>
            <div className="quick-chips" role="group" aria-label="Analysis mode">
              <button
                type="button"
                className={`chip-button ${mode === "quick" ? "active" : ""}`}
                aria-pressed={mode === "quick"}
                onClick={() => onModeChange?.("quick")}
              >
                Quick Analysis · Static
              </button>
              <button
                type="button"
                className={`chip-button ${mode === "full" ? "active" : ""}`}
                aria-pressed={mode === "full"}
                onClick={() => onModeChange?.("full")}
              >
                Full Agentic Analysis
              </button>
            </div>
            <p className="muted-copy">
              {mode === "quick"
                ? "Fast, deterministic dependency analysis. No Gemini request is made in this mode."
                : "Deeper tool-driven investigation with a reduced remote-call budget."}
            </p>
          </div>

          <div>
            <label className="field-label" htmlFor="agent-goal-input">
              Analysis Goal
            </label>
            <textarea
              id="agent-goal-input"
              rows={3}
              className="text-input"
              value={requestText}
              placeholder="e.g. What happens if calculate_total is modified?"
              onChange={(e) => onRequestChange(e.target.value)}
            />
          </div>

          <div className="agent-form-footer">
            <div className="quick-chips">
              <span>Templates:</span>
              {EXAMPLE_GOALS.map((ex) => (
                <button
                  type="button"
                  key={ex.label}
                  className="chip-button"
                  onClick={() => onRequestChange(ex.prompt)}
                >
                  {ex.label}
                </button>
              ))}
            </div>
            <button
              type="submit"
              className="btn-primary"
              disabled={loading || !file}
            >
              <BotIcon size={15} />{" "}
              {loading ? "Analyzing..." : mode === "quick" ? "Run Quick Analysis" : "Run Full Agentic Analysis"}
            </button>
          </div>
        </form>

        {loading && (
          <div className="agent-progress-bar" role="status">
            <span className="spinner-dot" />
            <span>
              {mode === "quick" ? "Tracing direct and indirect callers with static analysis..." : "CodeLens Agent is selecting tools and inspecting the repository..."}
            </span>
          </div>
        )}

        {error && (
          <p className="alert-error" role="alert">
            {error}
          </p>
        )}
      </section>

      {agentResult && (
        <>
          <div className="metrics-strip">
            <div className="metric-pill">
              <span>Repository</span>
              <strong>{agentResult.repository || file?.name || "Uploaded ZIP"}</strong>
            </div>
            <div className="metric-pill">
              <span>Python Files Used</span>
              <strong>{agentResult.python_files_used ?? "—"}</strong>
            </div>
            <div className="metric-pill">
              <span>Mode</span>
              <strong>{agentResult.mode === "quick" ? "Quick Analysis" : "Full Agentic"}</strong>
            </div>
            <div className="metric-pill">
              <span>Tools Invoked</span>
              <strong>
                {toolsUsed.length}
                {agentResult.tool_call_limit !== undefined
                  ? ` / ${agentResult.tool_call_limit} max`
                  : ""}
              </strong>
            </div>
          </div>

          <div className="agent-workspace-grid">
            <section className="panel agent-trace-panel">
              <div className="panel-header-row">
                <div>
                  <span className="eyebrow">EXECUTION TRACE</span>
                  <h3>
                    <TerminalIcon size={15} /> Tool Pipeline
                  </h3>
                </div>
              </div>

              {toolsUsed.length > 0 ? (
                <ol className="trace-timeline">
                  {toolsUsed.map((toolName, idx) => {
                    const meta = TOOL_METADATA[toolName] || {
                      label: toolName,
                      role: "Tool",
                      description: "Executed by the CodeLens agent.",
                    };
                    return (
                      <li className="trace-step-card" key={`${toolName}-${idx}`}>
                        <div className="trace-step-num">
                          {String(idx + 1).padStart(2, "0")}
                        </div>
                        <div className="trace-step-body">
                          <div className="trace-step-top">
                            <strong>{meta.label}</strong>
                            <span className="badge badge-neutral">{meta.role}</span>
                            <span className="badge badge-green">
                              <CheckCircleIcon size={11} /> Completed
                            </span>
                          </div>
                          <p>{meta.description}</p>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              ) : (
                <div className="empty-box">
                  <strong>No tool calls recorded</strong>
                  <p className="muted-copy">
                    The agent responded directly without invoking repository tools.
                  </p>
                </div>
              )}

              {agentResult.performance && (
                <details className="evidence-drawer" open>
                  <summary>Performance timings</summary>
                  <div className="evidence-drawer-body">
                    <DataValue value={agentResult.performance} />
                  </div>
                </details>
              )}

              <details className="evidence-drawer">
                <summary>Request &amp; Execution Metadata</summary>
                <div className="evidence-drawer-body">
                  <DataValue
                    value={{
                      request: agentResult.request,
                      tools_used: toolsUsed,
                      tool_call_limit: agentResult.tool_call_limit,
                      python_files_used: agentResult.python_files_used,
                    }}
                  />
                </div>
              </details>
            </section>

            <section className="panel agent-output-panel">
              <div className="panel-header-row">
                <div>
                  <span className="eyebrow">SYNTHESIZED OUTPUT</span>
                  <h3>
                    <BotIcon size={16} /> Agent Response
                  </h3>
                </div>
                <span className="badge badge-green">Complete</span>
              </div>

              <div className="agent-goal-quote">
                <span>Goal:</span> {agentResult.request || requestText}
              </div>

              {agentResult.mode === "quick" && agentResult.impact_report ? (
                <QuickImpactReport report={agentResult.impact_report} />
              ) : (
                <div className="agent-answer-prose">
                  <MarkdownRenderer content={agentResult.agent_answer || "The agent returned an empty response."} />
                </div>
              )}

              <details className="raw-drawer">
                <summary>Inspect raw agent response payload</summary>
                <DataValue value={agentResult} />
              </details>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
