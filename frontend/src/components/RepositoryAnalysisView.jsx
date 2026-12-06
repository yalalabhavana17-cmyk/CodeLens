import { useMemo, useState } from "react";
import CodeBlock from "./CodeBlock";
import { DataValue } from "./DataInspector";
import FileDropzone from "./FileDropzone";
import {
  AlertTriangleIcon,
  ClassIcon,
  FileCodeIcon,
  FunctionIcon,
  GitBranchIcon,
} from "./Icons";

function buildAstOutlineSnippet(fileResult) {
  if (!fileResult || fileResult.error) return "";
  const lines = [];

  if (fileResult.imports?.length) {
    lines.push("# Imports detected by AST");
    for (const imp of fileResult.imports) {
      lines.push(`import ${imp.module || "<relative>"}  # line ${imp.line}`);
    }
    lines.push("");
  }

  if (fileResult.classes?.length) {
    lines.push("# Classes");
    for (const cls of fileResult.classes) {
      lines.push(`class ${cls.name}:  # lines ${cls.line}-${cls.end_line || cls.line}`);
      if (cls.methods?.length) {
        for (const m of cls.methods) {
          lines.push(`    def ${m}(...): ...`);
        }
      } else {
        lines.push("    pass");
      }
      lines.push("");
    }
  }

  if (fileResult.functions?.length) {
    lines.push("# Functions & Methods");
    for (const fn of fileResult.functions) {
      const prefix = fn.is_async ? "async def" : "def";
      const params = (fn.parameters || []).join(", ");
      lines.push(
        `${prefix} ${fn.name}(${params}):  # lines ${fn.line}-${fn.end_line || fn.line}`
      );
    }
  }

  return lines.join("\n").trim() || "# Empty Python module (no top-level symbols detected)";
}

export default function RepositoryAnalysisView({
  file,
  onSelectFile,
  analysis,
  loading,
  error,
  onAnalyze,
  onInspectFunctionImpact,
}) {
  const [selectedPath, setSelectedPath] = useState(null);
  const [fileFilter, setFileFilter] = useState("");
  const [depTab, setDepTab] = useState("calls");

  const results = useMemo(() => analysis?.results || [], [analysis]);
  const filteredFiles = useMemo(() => {
    const q = fileFilter.trim().toLowerCase();
    if (!q) return results;
    return results.filter((item) => item.file.toLowerCase().includes(q));
  }, [results, fileFilter]);

  const activeFileResult = useMemo(() => {
    if (!results.length) return null;
    return results.find((r) => r.file === selectedPath) || filteredFiles[0] || results[0];
  }, [results, filteredFiles, selectedPath]);

  const dependencies = analysis?.dependencies || {};
  const functionCalls = useMemo(
    () => analysis?.dependencies?.function_calls || [],
    [analysis]
  );
  const importDependencies = dependencies.import_dependencies || [];
  const unresolvedCalls = dependencies.unresolved_calls || [];

  const fileOutgoingCalls = useMemo(() => {
    if (!activeFileResult) return [];
    return functionCalls.filter((c) => c.caller_file === activeFileResult.file);
  }, [functionCalls, activeFileResult]);

  const fileIncomingCalls = useMemo(() => {
    if (!activeFileResult) return [];
    return functionCalls.filter((c) => c.definition_file === activeFileResult.file);
  }, [functionCalls, activeFileResult]);

  return (
    <div className="view-stack">
      <section className="panel control-bar-panel">
        <div className="panel-title-group">
          <h2>Repository Analysis</h2>
          <p className="muted-copy">
            Parse Python files safely with AST, inspect file symbols, and examine module/call dependencies.
          </p>
        </div>

        <div className="control-grid">
          <FileDropzone
            file={file}
            onFileSelect={onSelectFile}
            label="Repository ZIP"
            compact
          />
          <div className="control-action-col">
            <button
              type="button"
              className="btn-primary"
              onClick={onAnalyze}
              disabled={loading || !file}
            >
              {loading ? "Analyzing AST..." : "Analyze Repository"}
            </button>
          </div>
        </div>

        {error && (
          <p className="alert-error" role="alert">
            {error}
          </p>
        )}
      </section>

      {analysis && (
        <>
          <div className="metrics-strip">
            <div className="metric-pill">
              <span>Repository</span>
              <strong>{analysis.repository}</strong>
            </div>
            <div className="metric-pill">
              <span>Python Files</span>
              <strong>{analysis.python_files_analyzed}</strong>
            </div>
            <div className="metric-pill">
              <span>Skipped</span>
              <strong>{analysis.skipped_files}</strong>
            </div>
            <div className="metric-pill">
              <span>Resolved Calls</span>
              <strong>{functionCalls.length}</strong>
            </div>
            <div className={`metric-pill ${unresolvedCalls.length ? "warn" : ""}`}>
              <span>Unresolved Calls</span>
              <strong>{unresolvedCalls.length}</strong>
            </div>
          </div>

          <section className="ide-explorer-grid">
            <aside className="panel explorer-sidebar">
              <div className="explorer-header">
                <span>FILES ({filteredFiles.length})</span>
              </div>
              <input
                type="search"
                className="text-input compact-input"
                placeholder="Filter files..."
                value={fileFilter}
                onChange={(e) => setFileFilter(e.target.value)}
              />
              <div className="explorer-file-list">
                {filteredFiles.length ? (
                  filteredFiles.map((item) => {
                    const isSelected = activeFileResult?.file === item.file;
                    return (
                      <button
                        type="button"
                        key={item.file}
                        className={`explorer-file-item ${isSelected ? "active" : ""}`}
                        onClick={() => setSelectedPath(item.file)}
                      >
                        <FileCodeIcon size={14} />
                        <span className="explorer-file-name" title={item.file}>
                          {item.file}
                        </span>
                        {item.error ? (
                          <span className="badge badge-red">Err</span>
                        ) : (
                          <span className="explorer-counts">
                            {item.functions?.length || 0}f · {item.classes?.length || 0}c
                          </span>
                        )}
                      </button>
                    );
                  })
                ) : (
                  <p className="muted-copy empty-msg">No matching Python files.</p>
                )}
              </div>
            </aside>

            <div className="panel explorer-detail">
              {activeFileResult ? (
                <>
                  <div className="detail-header">
                    <div>
                      <span className="eyebrow">MODULE INSPECTOR</span>
                      <h3 className="mono-heading">{activeFileResult.file}</h3>
                    </div>
                    <div className="summary-badges">
                      <span className="meta-chip">
                        {activeFileResult.functions?.length || 0} functions
                      </span>
                      <span className="meta-chip">
                        {activeFileResult.classes?.length || 0} classes
                      </span>
                      <span className="meta-chip">
                        {activeFileResult.imports?.length || 0} imports
                      </span>
                    </div>
                  </div>

                  {activeFileResult.error ? (
                    <div className="alert-error">
                      <AlertTriangleIcon size={16} />
                      <span>{activeFileResult.error}</span>
                    </div>
                  ) : (
                    <>
                      <CodeBlock
                        code={buildAstOutlineSnippet(activeFileResult)}
                        title="AST Signature & Import Outline"
                        badge="Static AST"
                        showLineNumbers={false}
                      />

                      {activeFileResult.classes?.length > 0 && (
                        <div className="symbol-block">
                          <h4>
                            <ClassIcon size={15} /> Classes
                          </h4>
                          <div className="symbol-table">
                            {activeFileResult.classes.map((cls, idx) => (
                              <div className="symbol-row" key={`${cls.name}-${idx}`}>
                                <div>
                                  <code className="mono-strong">{cls.name}</code>
                                  <span className="muted-inline">
                                    Lines {cls.line}–{cls.end_line || cls.line}
                                  </span>
                                </div>
                                <div className="param-pills">
                                  {cls.methods?.length ? (
                                    cls.methods.map((m) => (
                                      <button
                                        type="button"
                                        key={m}
                                        className="chip-button"
                                        title={`Inspect impact of ${cls.name}.${m}`}
                                        onClick={() =>
                                          onInspectFunctionImpact(`${cls.name}.${m}`)
                                        }
                                      >
                                        {m}()
                                      </button>
                                    ))
                                  ) : (
                                    <span className="muted-inline">No methods</span>
                                  )}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {activeFileResult.functions?.length > 0 && (
                        <div className="symbol-block">
                          <h4>
                            <FunctionIcon size={15} /> Functions &amp; Methods
                          </h4>
                          <div className="symbol-table">
                            {activeFileResult.functions.map((fn, idx) => (
                              <div className="symbol-row" key={`${fn.name}-${fn.line}-${idx}`}>
                                <div className="symbol-main">
                                  <code className="mono-strong">
                                    {fn.name}({(fn.parameters || []).join(", ")})
                                  </code>
                                  {fn.is_async && <span className="badge badge-blue">async</span>}
                                  <span className="muted-inline">
                                    Lines {fn.line}–{fn.end_line || fn.line}
                                  </span>
                                </div>
                                <button
                                  type="button"
                                  className="btn-ghost btn-sm"
                                  onClick={() => onInspectFunctionImpact(fn.name)}
                                >
                                  Trace Impact
                                </button>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {(fileOutgoingCalls.length > 0 || fileIncomingCalls.length > 0) && (
                        <div className="symbol-block">
                          <h4>
                            <GitBranchIcon size={15} /> Module Call Edges
                          </h4>
                          <div className="edge-columns">
                            <div>
                              <span className="sub-label">Outgoing Calls ({fileOutgoingCalls.length})</span>
                              {fileOutgoingCalls.length ? (
                                <ul className="edge-list">
                                  {fileOutgoingCalls.map((edge, idx) => (
                                    <li key={idx}>
                                      <code>
                                        {edge.caller_function?.qualified_name || "<module>"} →{" "}
                                        {edge.definition_qualified_name || edge.called_name}
                                      </code>
                                      <small>
                                        L{edge.call_line} · {edge.definition_file} ({edge.resolution_reason})
                                      </small>
                                    </li>
                                  ))}
                                </ul>
                              ) : (
                                <p className="muted-copy">None</p>
                              )}
                            </div>
                            <div>
                              <span className="sub-label">Incoming Calls ({fileIncomingCalls.length})</span>
                              {fileIncomingCalls.length ? (
                                <ul className="edge-list">
                                  {fileIncomingCalls.map((edge, idx) => (
                                    <li key={idx}>
                                      <code>
                                        {edge.caller_function?.qualified_name || "<module>"} →{" "}
                                        {edge.definition_qualified_name || edge.called_name}
                                      </code>
                                      <small>
                                        from {edge.caller_file}:L{edge.call_line}
                                      </small>
                                    </li>
                                  ))}
                                </ul>
                              ) : (
                                <p className="muted-copy">None</p>
                              )}
                            </div>
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </>
              ) : (
                <p className="muted-copy">Select a Python file from the explorer.</p>
              )}
            </div>
          </section>

          <section className="panel">
            <div className="panel-header-row">
              <div>
                <span className="eyebrow">GRAPH EDGES</span>
                <h3>Repository Dependencies</h3>
              </div>
              <div className="tab-pills">
                <button
                  type="button"
                  className={`tab-pill ${depTab === "calls" ? "active" : ""}`}
                  onClick={() => setDepTab("calls")}
                >
                  Resolved Calls ({functionCalls.length})
                </button>
                <button
                  type="button"
                  className={`tab-pill ${depTab === "imports" ? "active" : ""}`}
                  onClick={() => setDepTab("imports")}
                >
                  Module Imports ({importDependencies.length})
                </button>
                <button
                  type="button"
                  className={`tab-pill ${depTab === "unresolved" ? "active" : ""}`}
                  onClick={() => setDepTab("unresolved")}
                >
                  Unresolved ({unresolvedCalls.length})
                </button>
              </div>
            </div>

            {depTab === "calls" && (
              <div className="table-wrap">
                {functionCalls.length ? (
                  <table className="ide-table">
                    <thead>
                      <tr>
                        <th>Caller</th>
                        <th>Target</th>
                        <th>Call Site</th>
                        <th>Resolution</th>
                      </tr>
                    </thead>
                    <tbody>
                      {functionCalls.map((call, idx) => (
                        <tr key={idx}>
                          <td>
                            <code>{call.caller_function?.qualified_name || "<module>"}</code>
                          </td>
                          <td>
                            <code>{call.definition_qualified_name || call.called_name}</code>
                          </td>
                          <td>
                            <code>
                              {call.caller_file}:{call.call_line}
                            </code>
                          </td>
                          <td>
                            <span className="badge badge-green">{call.resolution_reason}</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="muted-copy">No resolved internal function calls detected.</p>
                )}
              </div>
            )}

            {depTab === "imports" && (
              <div className="table-wrap">
                {importDependencies.length ? (
                  <table className="ide-table">
                    <thead>
                      <tr>
                        <th>Source File</th>
                        <th>Depends On</th>
                        <th>Import Line</th>
                      </tr>
                    </thead>
                    <tbody>
                      {importDependencies.map((imp, idx) => (
                        <tr key={idx}>
                          <td>
                            <code>{imp.source_file}</code>
                          </td>
                          <td>
                            <code>{imp.depends_on}</code>
                          </td>
                          <td>
                            <code>L{imp.import_line}</code>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="muted-copy">No internal module import dependencies detected.</p>
                )}
              </div>
            )}

            {depTab === "unresolved" && (
              <div className="table-wrap">
                {unresolvedCalls.length ? (
                  <table className="ide-table">
                    <thead>
                      <tr>
                        <th>Call</th>
                        <th>Location</th>
                        <th>Status</th>
                        <th>Note</th>
                      </tr>
                    </thead>
                    <tbody>
                      {unresolvedCalls.map((item, idx) => (
                        <tr key={idx}>
                          <td>
                            <code>
                              {item.receiver_name
                                ? `${item.receiver_name}.${item.called_name}()`
                                : `${item.called_name}()`}
                            </code>
                          </td>
                          <td>
                            <code>
                              {item.caller_file}:{item.call_line}
                            </code>
                          </td>
                          <td>
                            <span className="badge badge-amber">{item.status}</span>
                          </td>
                          <td className="muted-copy">{item.message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="muted-copy">All recorded calls resolved cleanly.</p>
                )}
              </div>
            )}

            <details className="raw-drawer">
              <summary>Inspect raw dependency JSON</summary>
              <DataValue value={dependencies} />
            </details>
          </section>
        </>
      )}
    </div>
  );
}
