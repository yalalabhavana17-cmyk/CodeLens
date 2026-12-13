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
            Give the CodeLens agent an analysis goal. It selects bounded deterministic AST and RAG tools and synthesizes an evidence-backed response.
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
                Quick Analysis · 1 Gemini call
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
                ? "Fast evidence-first report using static analysis, cached TF-IDF retrieval, and one Gemini generation request."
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
              {mode === "quick" ? "Collecting static and RAG evidence, then generating one AI report..." : "CodeLens Agent is selecting tools and inspecting the repository..."}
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

              <div className="agent-answer-prose">
                <MarkdownRenderer content={agentResult.agent_answer || "The agent returned an empty response."} />
              </div>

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
