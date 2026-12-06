import { DataValue } from "./DataInspector";
import FileDropzone from "./FileDropzone";
import { AlertTriangleIcon, GitBranchIcon } from "./Icons";
import ImpactGraph from "./ImpactGraph";

export default function ChangeImpactView({
  file,
  onSelectFile,
  targetFunction,
  onTargetChange,
  suggestedFunctions = [],
  impactReport,
  loading,
  error,
  onAnalyzeImpact,
}) {
  const report = impactReport?.impact_report;
  const affected = report?.affected_components || [];
  const directCallers = affected.filter((c) => c.relationship === "direct_caller");
  const indirectCallers = affected.filter((c) => c.relationship !== "direct_caller");
  const unresolved = report?.unresolved_calls || [];
  const targetDefs = report?.target_definitions || [];

  return (
    <div className="view-stack">
      <section className="panel control-bar-panel">
        <div className="panel-title-group">
          <h2>Change Impact Analysis</h2>
          <p className="muted-copy">
            Trace direct and indirect callers across the static AST dependency graph and inspect unresolved dynamic calls.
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
            <label className="field-label" htmlFor="target-function-input">
              Target function or Class.method
            </label>
            <div className="inline-input-row">
              <input
                id="target-function-input"
                type="text"
                className="text-input"
                value={targetFunction}
                placeholder="e.g. calculate_total or PriceCalculator.calculate"
                onChange={(e) => onTargetChange(e.target.value)}
              />
              <button
                type="button"
                className="btn-primary"
                onClick={onAnalyzeImpact}
                disabled={loading || !file}
              >
                {loading ? "Tracing..." : "Analyze Impact"}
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

      {impactReport && report && (
        <>
          <div className="metrics-strip">
            <div className="metric-pill">
              <span>Target</span>
              <code>{impactReport.target_function}</code>
            </div>
            <div className="metric-pill">
              <span>Status</span>
              <strong className={report.found ? "text-green" : "text-red"}>
                {report.found ? "Found" : "Not Found"}
              </strong>
            </div>
            <div className="metric-pill">
              <span>Total Affected</span>
              <strong>{report.affected_count ?? affected.length}</strong>
            </div>
            <div className="metric-pill">
              <span>Direct Callers</span>
              <strong className="text-green">{directCallers.length}</strong>
            </div>
            <div className="metric-pill">
              <span>Indirect Callers</span>
              <strong className="text-amber">{indirectCallers.length}</strong>
            </div>
            <div className={`metric-pill ${unresolved.length ? "warn" : ""}`}>
              <span>Unresolved Calls</span>
              <strong>{unresolved.length}</strong>
            </div>
          </div>

          <section className="panel">
            <div className="panel-header-row">
              <div>
                <span className="eyebrow">IMPACT SUMMARY</span>
                <h3>
                  {report.found
                    ? `Impact Graph for ${impactReport.target_function}`
                    : report.message || "Target function not found"}
                </h3>
              </div>
              {targetDefs.length > 0 && (
                <div className="summary-badges">
                  {targetDefs.map((def, idx) => (
                    <span className="meta-chip accent" key={idx}>
                      Defined at {def.file}:L{def.line}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {report.found ? (
              <ImpactGraph impactReport={impactReport} />
            ) : (
              <p className="muted-copy">
                Verify the function or <code>Class.method</code> name in Repository Analysis and try again.
              </p>
            )}
          </section>

          {affected.length > 0 && (
            <section className="panel">
              <div className="panel-header-row">
                <div>
                  <span className="eyebrow">DEPENDENCY PATHS</span>
                  <h3>Affected Functions &amp; Call Sites</h3>
                </div>
              </div>
              <div className="table-wrap">
                <table className="ide-table">
                  <thead>
                    <tr>
                      <th>Impact Type</th>
                      <th>Affected Function</th>
                      <th>Location &amp; Call Line</th>
                      <th>Trace Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {affected.map((item, idx) => (
                      <tr key={idx}>
                        <td>
                          <span
                            className={`badge ${
                              item.relationship === "direct_caller"
                                ? "badge-green"
                                : "badge-amber"
                            }`}
                          >
                            {item.relationship === "direct_caller" ? "Direct" : "Indirect"}
                          </span>
                        </td>
                        <td>
                          <code>{item.qualified_name || item.function}</code>
                        </td>
                        <td>
                          <code>
                            {item.file} · def L{item.definition_line} (calls @ L{item.call_line})
                          </code>
                        </td>
                        <td className="muted-copy">
                          <span className="inline-icon-text">
                            <GitBranchIcon size={13} /> {item.reason}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {unresolved.length > 0 && (
            <section className="panel panel-warn">
              <div className="panel-header-row">
                <div>
                  <span className="eyebrow">STATIC LIMITATIONS</span>
                  <h3>
                    <AlertTriangleIcon size={16} /> Unresolved Calls ({unresolved.length})
                  </h3>
                </div>
              </div>
              <p className="muted-copy">
                These calls could not be statically resolved with certainty (e.g., dynamic dispatch or ambiguous symbols) and are reported conservatively rather than guessed.
              </p>
              <div className="table-wrap">
                <table className="ide-table">
                  <thead>
                    <tr>
                      <th>Expression</th>
                      <th>Location</th>
                      <th>Status</th>
                      <th>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {unresolved.map((u, idx) => (
                      <tr key={idx}>
                        <td>
                          <code>
                            {u.receiver_name
                              ? `${u.receiver_name}.${u.called_name}()`
                              : `${u.called_name}()`}
                          </code>
                        </td>
                        <td>
                          <code>
                            {u.caller_file}:{u.call_line}
                          </code>
                        </td>
                        <td>
                          <span className="badge badge-amber">{u.status}</span>
                        </td>
                        <td className="muted-copy">{u.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <details className="raw-drawer">
            <summary>Inspect raw impact report JSON</summary>
            <DataValue value={impactReport} />
          </details>
        </>
      )}
    </div>
  );
}
