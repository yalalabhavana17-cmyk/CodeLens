import CodeBlock from "./CodeBlock";
import { DataValue } from "./DataInspector";
import FileDropzone from "./FileDropzone";
import {
  AlertTriangleIcon,
  CheckCircleIcon,
  FileCodeIcon,
  GitBranchIcon,
  SparklesIcon,
} from "./Icons";

function confidenceClass(confidence) {
  const value = String(confidence || "").toLowerCase();
  if (value === "high") return "badge-green";
  if (value === "medium") return "badge-amber";
  if (value === "low") return "badge-red";
  return "badge-neutral";
}

export default function AiImpactReportView({
  file,
  onSelectFile,
  targetFunction,
  onTargetChange,
  suggestedFunctions = [],
  aiImpactReport,
  loading,
  error,
  onGenerate,
}) {
  const report = aiImpactReport?.impact_report || null;
  const staticImpact = report?.static_impact || {};
  const risks = report?.risks || report?.risk_analysis || [];
  const riskList = Array.isArray(risks) ? risks : risks ? [risks] : [];
  const tests = report?.suggested_tests || [];
  const testList = Array.isArray(tests) ? tests : tests ? [tests] : [];
  const evidence = report?.source_evidence || {};
  const definitions = evidence.definitions || [];
  const callSites = evidence.call_sites || [];
  const chunks = report?.retrieved_chunks || [];
  const summary =
    typeof report?.summary === "string"
      ? report.summary
      : report?.summary?.summary || "";

  return (
    <div className="view-stack">
      <section className="panel control-bar-panel">
        <div className="panel-title-group">
          <h2>AI Impact Report</h2>
          <p className="muted-copy">
            Combine deterministic AST call-site evidence and TF-IDF retrieval with Gemini to assess change risks and test coverage.
          </p>
        </div>

        <div className="impact-controls-grid">
          <FileDropzone
            file={file}
            onFileSelect={onSelectFile}
            label="Repository ZIP"
            compact
          />
          <div className="target-input-col">
            <label className="field-label" htmlFor="ai-target-function-input">
              Target function or Class.method
            </label>
            <div className="inline-input-row">
              <input
                id="ai-target-function-input"
                type="text"
                className="text-input"
                value={targetFunction}
                placeholder="e.g. calculate_total"
                onChange={(e) => onTargetChange(e.target.value)}
              />
              <button
                type="button"
                className="btn-primary"
                onClick={onGenerate}
                disabled={loading || !file}
              >
                {loading ? "Generating Report..." : "Generate AI Report"}
              </button>
            </div>
            {suggestedFunctions.length > 0 && (
              <div className="quick-chips">
                <span>Detected symbols:</span>
                {suggestedFunctions.slice(0, 8).map((fn) => (
                  <button
                    type="button"
                    key={fn}
                    className={`chip-button ${targetFunction === fn ? "active" : ""}`}
                    onClick={() => onTargetChange(fn)}
                  >
                    {fn}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {error && (
          <p className="alert-error" role="alert">
            {error}
          </p>
        )}
      </section>

      {aiImpactReport && report && (
        <>
          <section className="panel report-banner">
            <div>
              <span className="eyebrow">EVIDENCE-AWARE CHANGE REPORT</span>
              <h3>
                {aiImpactReport.target_function} ·{" "}
                <span className="muted-inline">{aiImpactReport.repository}</span>
              </h3>
            </div>
            <div className="summary-badges">
              <span className="meta-chip accent">
                Static affected: {staticImpact.affected_count ?? 0}
              </span>
              <span className="meta-chip">
                AST definitions: {definitions.length}
              </span>
              <span className="meta-chip">
                Call-site snippets: {callSites.length}
              </span>
              <span className="meta-chip">RAG chunks: {chunks.length}</span>
            </div>
          </section>

          <div className="report-two-col">
            {/* LEFT / AI-GENERATED ASSESSMENT */}
            <div className="report-column">
              <div className="column-badge column-badge-ai">
                <SparklesIcon size={14} /> AI-Generated Analysis (Gemini)
              </div>

              <section className="panel panel-ai">
                <span className="eyebrow">EXECUTIVE SUMMARY</span>
                <h3>Impact Summary</h3>
                <p className="body-copy">
                  {summary || "No summary was provided by the AI analysis."}
                </p>
              </section>

              <section className="panel panel-ai">
                <span className="eyebrow">RISK ASSESSMENT ({riskList.length})</span>
                <h3>Potential Change Risks</h3>
                {riskList.length > 0 ? (
                  <div className="risk-stack">
                    {riskList.map((risk, idx) => {
                      const item = typeof risk === "string" ? { risk } : risk;
                      return (
                        <article className="risk-card-ide" key={idx}>
                          <div className="risk-card-head">
                            <div className="risk-title-group">
                              <span className="risk-index">
                                #{String(idx + 1).padStart(2, "0")}
                              </span>
                              <h4>
                                {item.component ||
                                  item.function ||
                                  `Affected component ${idx + 1}`}
                              </h4>
                            </div>
                            {item.confidence && (
                              <span className={`badge ${confidenceClass(item.confidence)}`}>
                                {item.confidence} confidence
                              </span>
                            )}
                          </div>
                          {item.file && (
                            <div className="risk-file">
                              <code>{item.file}</code>
                            </div>
                          )}
                          <p className="risk-desc">
                            {item.risk ||
                              item.description ||
                              item.reason ||
                              "No risk description provided."}
                          </p>
                          {item.evidence && (
                            <div className="risk-evidence">
                              <span>Cited Evidence</span>
                              <p>{item.evidence}</p>
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>
                ) : (
                  <p className="muted-copy">No structured risk entries were returned.</p>
                )}
              </section>

              <section className="panel panel-ai">
                <span className="eyebrow">RECOMMENDED VERIFICATION</span>
                <h3>Suggested Tests ({testList.length})</h3>
                {testList.length > 0 ? (
                  <ul className="test-checklist">
                    {testList.map((test, idx) => (
                      <li key={idx}>
                        <CheckCircleIcon size={15} className="text-green" />
                        <div>
                          {typeof test === "string" ? (
                            <span>{test}</span>
                          ) : (
                            <DataValue value={test} />
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted-copy">No suggested tests were returned.</p>
                )}
              </section>

              {report.limitations && (
                <section className="panel panel-warn">
                  <span className="eyebrow">UNCERTAINTY &amp; SCOPE</span>
                  <h3>
                    <AlertTriangleIcon size={15} /> Limitations
                  </h3>
                  {Array.isArray(report.limitations) ? (
                    <ul className="limitation-list">
                      {report.limitations.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted-copy">{report.limitations}</p>
                  )}
                </section>
              )}
            </div>

            {/* RIGHT / DETERMINISTIC STATIC + RAG EVIDENCE */}
            <div className="report-column">
              <div className="column-badge column-badge-static">
                <GitBranchIcon size={14} /> Deterministic Static &amp; RAG Evidence
              </div>

              <section className="panel panel-static">
                <span className="eyebrow">STATIC CALL GRAPH</span>
                <h3>Affected Components ({staticImpact.affected_count ?? 0})</h3>
                {staticImpact.affected_components?.length ? (
                  <div className="static-caller-list">
                    {staticImpact.affected_components.map((comp, idx) => (
                      <div className="static-caller-row" key={idx}>
                        <span
                          className={`badge ${
                            comp.relationship === "direct_caller"
                              ? "badge-green"
                              : "badge-amber"
                          }`}
                        >
                          {comp.relationship === "direct_caller" ? "Direct" : "Indirect"}
                        </span>
                        <div className="static-caller-info">
                          <code>{comp.qualified_name || comp.function}</code>
                          <small>
                            {comp.file} · def L{comp.definition_line} · call L{comp.call_line}
                          </small>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted-copy">
                    {staticImpact.message || "No static callers detected."}
                  </p>
                )}
              </section>

              <section className="panel panel-static">
                <span className="eyebrow">AST SOURCE DEFINITIONS ({definitions.length})</span>
                <h3>Verified Function Source</h3>
                {definitions.length > 0 ? (
                  <div className="evidence-code-stack">
                    {definitions.map((def, idx) => (
                      <div key={idx} className="evidence-block">
                        <div className="evidence-block-head">
                          <code>
                            {def.file} · {def.name} (L{def.definition_line}
                            {def.end_line ? `–L${def.end_line}` : ""})
                          </code>
                          <span className="badge badge-neutral">{def.role || "definition"}</span>
                        </div>
                        {def.found && def.code ? (
                          <CodeBlock
                            code={def.code}
                            startLine={def.definition_line || 1}
                          />
                        ) : (
                          <p className="muted-copy">
                            {def.note || "Definition source unavailable."}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted-copy">No AST source definitions extracted.</p>
                )}
              </section>

              <section className="panel panel-static">
                <span className="eyebrow">CALL-SITE CONTEXT ({callSites.length})</span>
                <h3>Call-Site Snippets</h3>
                {callSites.length > 0 ? (
                  <div className="evidence-code-stack">
                    {callSites.map((site, idx) => (
                      <div key={idx} className="evidence-block">
                        <div className="evidence-block-head">
                          <code>
                            {site.file}:L{site.line} ({site.function})
                          </code>
                          {site.relationship && (
                            <span
                              className={`badge ${
                                site.relationship === "direct_caller"
                                  ? "badge-green"
                                  : "badge-amber"
                              }`}
                            >
                              {site.relationship}
                            </span>
                          )}
                        </div>
                        {site.code ? (
                          <CodeBlock code={site.code} />
                        ) : (
                          <p className="muted-copy">{site.note || "Snippet unavailable."}</p>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted-copy">No call-site snippets recorded.</p>
                )}
              </section>

              {chunks.length > 0 && (
                <section className="panel panel-static">
                  <span className="eyebrow">SUPPLEMENTARY RAG RETRIEVAL ({chunks.length})</span>
                  <h3>Retrieved Code Chunks</h3>
                  <div className="chunk-list">
                    {chunks.map((chunk, idx) => (
                      <details className="evidence-drawer" key={idx}>
                        <summary>
                          <FileCodeIcon size={14} />
                          <code>{chunk.name || "Chunk"}</code>
                          <span className="muted-inline">
                            {chunk.file} · L{chunk.start_line}–{chunk.end_line}
                          </span>
                          {chunk.relevance_score !== undefined && (
                            <span className="score-pill">
                              score {chunk.relevance_score}
                            </span>
                          )}
                        </summary>
                        <div className="evidence-drawer-body">
                          <DataValue value={chunk} />
                        </div>
                      </details>
                    ))}
                  </div>
                </section>
              )}
            </div>
          </div>

          <details className="raw-drawer">
            <summary>Inspect complete report JSON</summary>
            <DataValue value={report} />
          </details>
        </>
      )}
    </div>
  );
}
