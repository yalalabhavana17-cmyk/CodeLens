import { useState } from "react";
import "./App.css";

const API_BASE_URL = "http://127.0.0.1:8000";

function App() {
  const [activePage, setActivePage] = useState("Overview");

  // Repository Analysis state
  const [selectedFile, setSelectedFile] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Change Impact state
  const [impactFile, setImpactFile] = useState(null);
  const [targetFunction, setTargetFunction] = useState("calculate_total");
  const [impactReport, setImpactReport] = useState(null);
  const [impactLoading, setImpactLoading] = useState(false);
  const [impactError, setImpactError] = useState("");

  // AI Impact Report state
  const [aiImpactFile, setAiImpactFile] = useState(null);
  const [aiTargetFunction, setAiTargetFunction] =
    useState("calculate_total");
  const [aiImpactReport, setAiImpactReport] = useState(null);
  const [aiImpactLoading, setAiImpactLoading] = useState(false);
  const [aiImpactError, setAiImpactError] = useState("");

  // Ask Your Codebase state
  const [askFile, setAskFile] = useState(null);
  const [askQuestion, setAskQuestion] = useState("");
  const [askResult, setAskResult] = useState(null);
  const [askLoading, setAskLoading] = useState(false);
  const [askError, setAskError] = useState("");

  // Agentic Analysis state
  const [agentFile, setAgentFile] = useState(null);
  const [agentRequest, setAgentRequest] = useState(
    "What happens if calculate_total is modified?"
  );
  const [agentResult, setAgentResult] = useState(null);
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentError, setAgentError] = useState("");

  const menuItems = [
    "Overview",
    "Repository Analysis",
    "Change Impact",
    "AI Impact Report",
    "Ask Your Codebase",
    "Agentic Analysis",
  ];

  // -----------------------------------------
  // Repository Analysis
  // -----------------------------------------
  async function handleAnalyzeRepository() {
    if (!selectedFile) {
      setError("Please select a ZIP file first.");
      return;
    }

    if (!selectedFile.name.toLowerCase().endsWith(".zip")) {
      setError("Please select a valid ZIP file.");
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);

    setLoading(true);
    setError("");
    setAnalysis(null);

    try {
      const response = await fetch(
        `${API_BASE_URL}/analyze-repository`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Repository analysis failed."
        );
      }

      setAnalysis(data);
    } catch (err) {
      setError(
        err.message ||
          "Could not connect to the FastAPI backend. Check that it is running."
      );
    } finally {
      setLoading(false);
    }
  }

  function renderRepositoryAnalysis() {
    return (
      <section className="content-panel repository-panel">
        <div className="panel-icon">
          {getIcon("Repository Analysis")}
        </div>

        <h2>Analyze your repository</h2>

        <p>
          Upload a Python project ZIP to inspect files,
          definitions, and dependencies.
        </p>

        <input
          type="file"
          accept=".zip,application/zip"
          onChange={(event) => {
            setSelectedFile(event.target.files?.[0] || null);
            setAnalysis(null);
            setError("");
          }}
        />

        {selectedFile && (
          <p>Selected file: {selectedFile.name}</p>
        )}

        <button
          className="primary-button"
          onClick={handleAnalyzeRepository}
          disabled={loading}
        >
          {loading ? "Analyzing..." : "Analyze Repository"}
        </button>

        {loading && (
          <p className="repository-status">
            Analyzing Python files and dependencies. Please wait...
          </p>
        )}

        {error && (
          <p className="repository-error" role="alert">
            {error}
          </p>
        )}

        {analysis && (
          <div className="repository-results">
            <h3>Analysis completed</h3>

            <p>
              Repository: <strong>{analysis.repository}</strong>
            </p>

            <div className="repository-stats">
              <div>
                <span>Python files analyzed</span>
                <strong>{analysis.python_files_analyzed}</strong>
              </div>

              <div>
                <span>Files skipped</span>
                <strong>{analysis.skipped_files}</strong>
              </div>

              <div>
                <span>File results</span>
                <strong>{analysis.results?.length ?? 0}</strong>
              </div>
            </div>

            <h3>Python file details</h3>

            {analysis.results?.length ? (
              analysis.results.map((result, index) => (
                <details
                  key={`${result.file || result.filename || "file"}-${index}`}
                  className="repository-result"
                >
                  <summary>
                    {result.file ||
                      result.filename ||
                      `Python file ${index + 1}`}
                  </summary>

                  <DataObject data={result} />
                </details>
              ))
            ) : (
              <p>No Python files were found in the ZIP.</p>
            )}

            <h3>Dependencies and relationships</h3>

            <DataValue value={analysis.dependencies} />
          </div>
        )}

        <button
          className="primary-button"
          onClick={() => setActivePage("Overview")}
        >
          Back to Overview
        </button>
      </section>
    );
  }

  // -----------------------------------------
  // Change Impact Analysis
  // -----------------------------------------
  async function handleAnalyzeImpact() {
    if (!impactFile) {
      setImpactError("Please select a repository ZIP file.");
      return;
    }

    if (!impactFile.name.toLowerCase().endsWith(".zip")) {
      setImpactError("Please select a valid ZIP file.");
      return;
    }

    if (!targetFunction.trim()) {
      setImpactError("Please enter a function name.");
      return;
    }

    const formData = new FormData();
    formData.append("file", impactFile);

    setImpactLoading(true);
    setImpactError("");
    setImpactReport(null);

    try {
      const query = new URLSearchParams({
        target_function: targetFunction.trim(),
      });

      const response = await fetch(
        `${API_BASE_URL}/analyze-impact?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Change impact analysis failed."
        );
      }

      setImpactReport(data);
    } catch (err) {
      setImpactError(
        err.message ||
          "Could not connect to the FastAPI backend. Check that it is running."
      );
    } finally {
      setImpactLoading(false);
    }
  }

  function renderChangeImpact() {
    return (
      <section className="content-panel repository-panel">
        <div className="panel-icon">
          {getIcon("Change Impact")}
        </div>

        <h2>Change Impact Analysis</h2>

        <p>
          Upload a Python repository ZIP and enter the function
          you want to change. CodeLens will identify functions
          that may be affected.
        </p>

        <div className="impact-form">
          <label htmlFor="impact-file">
            Repository ZIP file
          </label>

          <input
            id="impact-file"
            type="file"
            accept=".zip,application/zip"
            onChange={(event) => {
              setImpactFile(event.target.files?.[0] || null);
              setImpactReport(null);
              setImpactError("");
            }}
          />

          {impactFile && (
            <p>Selected file: {impactFile.name}</p>
          )}

          <label htmlFor="target-function">
            Target function name
          </label>

          <input
            id="target-function"
            type="text"
            value={targetFunction}
            placeholder="e.g. calculate_total"
            onChange={(event) => {
              setTargetFunction(event.target.value);
              setImpactReport(null);
              setImpactError("");
            }}
          />

          <button
            className="primary-button"
            onClick={handleAnalyzeImpact}
            disabled={impactLoading}
          >
            {impactLoading
              ? "Analyzing..."
              : "Analyze Change Impact"}
          </button>
        </div>

        {impactLoading && (
          <p className="repository-status">
            Analyzing dependencies and affected functions.
            Please wait...
          </p>
        )}

        {impactError && (
          <p className="repository-error" role="alert">
            {impactError}
          </p>
        )}

        {impactReport && (
          <div className="repository-results">
            <h3>Impact analysis completed</h3>

            <p>
              Repository:{" "}
              <strong>{impactReport.repository}</strong>
            </p>

            <p>
              Target function:{" "}
              <strong>{impactReport.target_function}</strong>
            </p>

            <h3>Impact report</h3>

            <DataValue value={impactReport.impact_report} />
          </div>
        )}

        <button
          className="primary-button"
          onClick={() => setActivePage("Overview")}
        >
          Back to Overview
        </button>
      </section>
    );
  }

  // -----------------------------------------
  // AI Impact Report using Gemini
  // -----------------------------------------
  async function handleGenerateAIImpactReport() {
    if (!aiImpactFile) {
      setAiImpactError("Please select a repository ZIP file.");
      return;
    }

    if (!aiImpactFile.name.toLowerCase().endsWith(".zip")) {
      setAiImpactError("Please select a valid ZIP file.");
      return;
    }

    if (!aiTargetFunction.trim()) {
      setAiImpactError("Please enter a function name.");
      return;
    }

    const formData = new FormData();
    formData.append("file", aiImpactFile);

    setAiImpactLoading(true);
    setAiImpactError("");
    setAiImpactReport(null);

    try {
      const query = new URLSearchParams({
        target_function: aiTargetFunction.trim(),
      });

      const response = await fetch(
        `${API_BASE_URL}/analyze-impact-ai?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "AI impact report generation failed."
        );
      }

      setAiImpactReport(data);
    } catch (err) {
      setAiImpactError(
        err.message ||
          "Could not connect to the backend. Check that FastAPI is running."
      );
    } finally {
      setAiImpactLoading(false);
    }
  }

  function renderAIImpactReport() {
    return (
      <section className="content-panel repository-panel">
        <div className="panel-icon">
          {getIcon("AI Impact Report")}
        </div>

        <h2>AI Impact Report</h2>

        <p>
          Generate an AI-assisted change impact report with
          potential risks and suggested tests for your target function.
        </p>

        <div className="impact-form">
          <label htmlFor="ai-impact-file">
            Repository ZIP file
          </label>

          <input
            id="ai-impact-file"
            type="file"
            accept=".zip,application/zip"
            onChange={(event) => {
              setAiImpactFile(event.target.files?.[0] || null);
              setAiImpactReport(null);
              setAiImpactError("");
            }}
          />

          {aiImpactFile && (
            <p>Selected file: {aiImpactFile.name}</p>
          )}

          <label htmlFor="ai-target-function">
            Target function name
          </label>

          <input
            id="ai-target-function"
            type="text"
            value={aiTargetFunction}
            placeholder="e.g. calculate_total"
            onChange={(event) => {
              setAiTargetFunction(event.target.value);
              setAiImpactReport(null);
              setAiImpactError("");
            }}
          />

          <button
            className="primary-button"
            onClick={handleGenerateAIImpactReport}
            disabled={aiImpactLoading}
          >
            {aiImpactLoading
              ? "Generating AI Report..."
              : "Generate AI Impact Report"}
          </button>
        </div>

        {aiImpactLoading && (
          <p className="repository-status">
            Gemini is analyzing the target function and preparing
            the report. Please wait...
          </p>
        )}

        {aiImpactError && (
          <p className="repository-error" role="alert">
            {aiImpactError}
          </p>
        )}

        
{aiImpactReport && (
  <div className="repository-results ai-report">
    {(() => {
      const report = aiImpactReport.impact_report || {};
      const staticImpact = report.static_impact || {};
      const risks = report.risks || report.risk_analysis || [];
      const tests = report.suggested_tests || [];
      const evidence = report.source_evidence || {};
      const chunks = report.retrieved_chunks || [];

      const summary =
        typeof report.summary === "string"
          ? report.summary
          : report.summary?.summary || "";

      const riskList = Array.isArray(risks)
        ? risks
        : risks
          ? [risks]
          : [];

      const testList = Array.isArray(tests)
        ? tests
        : tests
          ? [tests]
          : [];

      const getConfidenceClass = (confidence) => {
        const value = String(confidence || "").toLowerCase();
        if (value === "high") return "confidence-high";
        if (value === "medium") return "confidence-medium";
        if (value === "low") return "confidence-low";
        return "";
      };

      return (
        <>
          <div className="ai-report-heading">
            <div>
              <span className="ai-report-eyebrow">
                CODELENS · ANALYSIS COMPLETE
              </span>
              <h3>AI Impact Report</h3>
              <p>
                Repository: <strong>{aiImpactReport.repository}</strong>
              </p>
              <p>
                Target:{" "}
                <strong>
                  {aiImpactReport.target_function}
                </strong>
              </p>
            </div>
            <span className="ai-report-success">
              Analysis complete
            </span>
          </div>

          <section className="ai-report-section">
            <h3>01 · AI Summary</h3>
            <p>
              {summary ||
                "No summary was provided by the AI analysis."}
            </p>
          </section>

          <section className="ai-report-section">
            <h3>02 · Risk Analysis</h3>

            {riskList.length > 0 ? (
              <div className="ai-risk-grid">
                {riskList.map((risk, index) => {
                  const item =
                    typeof risk === "string"
                      ? { risk }
                      : risk;

                  return (
                    <article
                      className="ai-risk-card"
                      key={index}
                    >
                      <div className="ai-risk-card-top">
                        <span className="ai-risk-number">
                          Risk {String(index + 1).padStart(2, "0")}
                        </span>

                        {item.confidence && (
                          <span
                            className={`ai-confidence ${getConfidenceClass(
                              item.confidence
                            )}`}
                          >
                            {item.confidence} confidence
                          </span>
                        )}
                      </div>

                      <h4>
                        {item.component ||
                          item.function ||
                          `Affected component ${index + 1}`}
                      </h4>

                      {item.file && (
                        <p className="ai-report-muted">
                          {item.file}
                        </p>
                      )}

                      <p>
                        {item.risk ||
                          item.description ||
                          item.reason ||
                          "No risk description provided."}
                      </p>

                      {item.evidence && (
                        <div className="ai-evidence-box">
                          <strong>Evidence</strong>
                          <p>{item.evidence}</p>
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            ) : (
              <p>No structured risk entries were returned.</p>
            )}
          </section>

          <section className="ai-report-section">
            <h3>03 · Static Impact</h3>
            <DataValue value={staticImpact} />
          </section>

          <section className="ai-report-section">
            <h3>04 · Suggested Tests</h3>

            {testList.length > 0 ? (
              <div className="ai-test-list">
                {testList.map((test, index) => (
                  <div className="ai-test-item" key={index}>
                    <span className="ai-test-check">✓</span>
                    <div>
                      {typeof test === "string" ? (
                        <p>{test}</p>
                      ) : (
                        <DataValue value={test} />
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p>No suggested tests were returned.</p>
            )}
          </section>

          {report.limitations && (
            <section className="ai-report-section">
              <h3>05 · Limitations</h3>
              {Array.isArray(report.limitations) ? (
                <ul>
                  {report.limitations.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p>{report.limitations}</p>
              )}
            </section>
          )}

          <section className="ai-report-section">
            <h3>06 · Source Evidence</h3>

            {Object.keys(evidence).length > 0 ? (
              <DataValue value={evidence} />
            ) : (
              <p>No separate source evidence was returned.</p>
            )}

            {chunks.length > 0 && (
              <>
                <h4>Retrieved Code Chunks</h4>
                {chunks.map((chunk, index) => (
                  <details
                    className="ai-code-chunk"
                    key={index}
                  >
                    <summary>
                      {chunk.name ||
                        chunk.function ||
                        "Code snippet"}
                      {" · "}
                      {chunk.file || "Unknown file"}
                      {chunk.start_line
                        ? ` · Line ${chunk.start_line}`
                        : ""}
                    </summary>
                    <DataValue value={chunk} />
                  </details>
                ))}
              </>
            )}
          </section>

          <details className="ai-raw-details">
            <summary>View complete report data</summary>
            <DataValue value={report} />
          </details>
        </>
      );
    })()}
  </div>
)}


        <button
          className="primary-button"
          onClick={() => setActivePage("Overview")}
        >
          Back to Overview
        </button>
      </section>
    );
  }

  // -----------------------------------------
  // Ask Your Codebase
  // -----------------------------------------
  async function handleAskCodebase() {
    if (!askFile) {
      setAskError("Please select a repository ZIP file.");
      return;
    }

    if (!askFile.name.toLowerCase().endsWith(".zip")) {
      setAskError("Please select a valid ZIP file.");
      return;
    }

    if (!askQuestion.trim()) {
      setAskError("Please enter a question about your codebase.");
      return;
    }

    const formData = new FormData();
    formData.append("file", askFile);

    setAskLoading(true);
    setAskError("");
    setAskResult(null);

    try {
      const query = new URLSearchParams({
        question: askQuestion.trim(),
      });

      const response = await fetch(
        `${API_BASE_URL}/ask-codebase?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to answer the codebase question."
        );
      }

      setAskResult(data);
    } catch (err) {
      setAskError(
        err.message ||
          "Could not connect to the FastAPI backend. Check that it is running."
      );
    } finally {
      setAskLoading(false);
    }
  }

  function renderAskCodebase() {
    return (
      <section className="content-panel repository-panel">
        <div className="panel-icon">{getIcon("Ask Your Codebase")}</div>

        <h2>Ask Your Codebase</h2>
        <p>
          Ask natural-language questions about your Python repository and
          explore relevant functions, definitions, and code snippets.
        </p>

        <form
          className="impact-form"
          onSubmit={(event) => {
            event.preventDefault();
            handleAskCodebase();
          }}
        >
          <label htmlFor="ask-codebase-file">Repository ZIP file</label>
          <input
            id="ask-codebase-file"
            type="file"
            accept=".zip,application/zip"
            onChange={(event) => {
              setAskFile(event.target.files?.[0] || null);
              setAskResult(null);
              setAskError("");
            }}
          />

          {askFile && <p>Selected file: {askFile.name}</p>}

          <label htmlFor="ask-codebase-question">Your question</label>
          <textarea
            id="ask-codebase-question"
            rows={4}
            value={askQuestion}
            placeholder="e.g. Where is calculate_total defined?"
            onChange={(event) => {
              setAskQuestion(event.target.value);
              setAskResult(null);
              setAskError("");
            }}
          />

          <button
            type="submit"
            className="primary-button"
            disabled={askLoading}
          >
            {askLoading ? "Analyzing Codebase..." : "Ask Your Codebase"}
          </button>
        </form>

        {askLoading && (
          <p className="repository-status" role="status">
            Searching your repository for relevant code. Please wait...
          </p>
        )}

        {askError && (
          <p className="repository-error" role="alert">{askError}</p>
        )}

        {askResult && (
          <div className="repository-results ai-report">
            <div className="ai-report-heading">
              <div>
                <span className="ai-report-eyebrow">CODELENS · CODEBASE Q&amp;A</span>
                <h3>Answer</h3>
                <p>
                  Repository: <strong>{askResult.repository}</strong>
                </p>
                <p>
                  Python files used: <strong>{askResult.python_files_used}</strong>
                </p>
              </div>
              <span className="ai-report-success">Response received</span>
            </div>

            <section className="ai-report-section">
              <h3>Your Question</h3>
              <p>{askResult.question}</p>
            </section>

            <section className="ai-report-section">
              <h3>CodeLens Answer</h3>
              <p className="ask-answer">{askResult.answer}</p>
            </section>

            <section className="ai-report-section">
              <h3>Retrieved Code Evidence</h3>
              {Array.isArray(askResult.retrieved_chunks) &&
              askResult.retrieved_chunks.length > 0 ? (
                askResult.retrieved_chunks.map((chunk, index) => (
                  <details className="ai-code-chunk" key={index} open={index === 0}>
                    <summary>
                      {chunk.name || chunk.function || chunk.function_name || `Code snippet ${index + 1}`}
                      {" · "}
                      {chunk.file || chunk.filename || "Source file"}
                      {(chunk.start_line || chunk.startLine || chunk.line)
                        ? ` · Line ${chunk.start_line || chunk.startLine || chunk.line}`
                        : ""}
                    </summary>
                    <DataValue value={chunk} />
                  </details>
                ))
              ) : (
                <p>No relevant code snippets were retrieved for this question.</p>
              )}
            </section>
          </div>
        )}

        <button
          type="button"
          className="primary-button"
          onClick={() => setActivePage("Overview")}
        >
          Back to Overview
        </button>
      </section>
    );
  }

  // -----------------------------------------
  // Agentic Analysis
  // -----------------------------------------
  async function handleAgentAnalysis() {
    if (!agentFile) {
      setAgentError("Please select a repository ZIP file.");
      return;
    }

    if (!agentFile.name.toLowerCase().endsWith(".zip")) {
      setAgentError("Please select a valid ZIP file.");
      return;
    }

    if (!agentRequest.trim()) {
      setAgentError("Please describe what you want the agent to analyze.");
      return;
    }

    const formData = new FormData();
    formData.append("file", agentFile);

    setAgentLoading(true);
    setAgentError("");
    setAgentResult(null);

    try {
      const query = new URLSearchParams({
        request: agentRequest.trim(),
      });

      const response = await fetch(
        `${API_BASE_URL}/agent/analyze?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      const responseText = await response.text();

      let data;
      try {
        data = responseText ? JSON.parse(responseText) : {};
      } catch {
        data = { detail: responseText || "The backend returned an empty response." };
      }

      if (!response.ok) {
        throw new Error(
          `HTTP ${response.status}: ${
            data.detail || "Agentic analysis failed."
          }`
        );
      }

setAgentResult(data);
    } catch (err) {
      setAgentError(
        err.message ||
          "Could not connect to the FastAPI backend. Check that it is running."
      );
    } finally {
      setAgentLoading(false);
    }
  }

  function renderAgenticAnalysis() {
    return (
      <section className="content-panel repository-panel agent-panel">
        <div className="panel-icon">{getIcon("Agentic Analysis")}</div>

        <h2>Agentic Codebase Analysis</h2>
        <p>
          Give CodeLens a goal in natural language. The agent can inspect
          repository structure, trace change impact, search relevant code,
          and generate an AI impact report by choosing the tools it needs.
        </p>

        <form
          className="impact-form"
          onSubmit={(event) => {
            event.preventDefault();
            handleAgentAnalysis();
          }}
        >
          <label htmlFor="agent-repository-file">Repository ZIP file</label>
          <input
            id="agent-repository-file"
            type="file"
            accept=".zip,application/zip"
            onChange={(event) => {
              setAgentFile(event.target.files?.[0] || null);
              setAgentResult(null);
              setAgentError("");
            }}
          />

          {agentFile && (
            <p className="agent-selected-file">
              Selected repository: <strong>{agentFile.name}</strong>
            </p>
          )}

          <label htmlFor="agent-request">What should the agent investigate?</label>
          <textarea
            id="agent-request"
            rows={4}
            value={agentRequest}
            placeholder="e.g. What happens if calculate_total is modified?"
            onChange={(event) => {
              setAgentRequest(event.target.value);
              setAgentResult(null);
              setAgentError("");
            }}
          />

          <div className="agent-examples">
            <span>Try an example:</span>
            <button
              type="button"
              className="agent-example-button"
              onClick={() => {
                setAgentRequest("What happens if calculate_total is modified?");
                setAgentResult(null);
                setAgentError("");
              }}
            >
              Change impact
            </button>
            <button
              type="button"
              className="agent-example-button"
              onClick={() => {
                setAgentRequest("Where is calculate_total defined and how is it used?");
                setAgentResult(null);
                setAgentError("");
              }}
            >
              Find code usage
            </button>
            <button
              type="button"
              className="agent-example-button"
              onClick={() => {
                setAgentRequest("Inspect the repository and identify important dependencies.");
                setAgentResult(null);
                setAgentError("");
              }}
            >
              Inspect dependencies
            </button>
          </div>

          <button
            type="submit"
            className="primary-button"
            disabled={agentLoading}
          >
            {agentLoading ? "Agent is working..." : "Run Agentic Analysis"}
          </button>
        </form>

        {agentLoading && (
          <div className="agent-working" role="status">
            <span className="agent-working-dot" />
            <div>
              <strong>CodeLens Agent is analyzing your repository</strong>
              <p>
                The agent is deciding which analysis tools to use. This may
                take a little longer than a standard codebase query.
              </p>
            </div>
          </div>
        )}

        {agentError && (
          <p className="repository-error" role="alert">{agentError}</p>
        )}

        {agentResult && (
          <div className="repository-results ai-report agent-results">
            <div className="agent-report-topline">
              <div>
                <span className="ai-report-eyebrow">CODELENS / AGENT WORKSPACE</span>
                <h3>Analysis report</h3>
                <p className="agent-report-subtitle">
                  A structured view of the agent's answer and the tools reported for this run.
                </p>
              </div>
              <span className="ai-report-success"><span className="agent-success-dot" /> Analysis complete</span>
            </div>

            <div className="agent-summary-grid">
              <article className="agent-summary-card agent-summary-repository">
                <span className="agent-summary-label">REPOSITORY</span>
                <strong title={agentResult.repository || agentFile?.name || "Uploaded repository"}>
                  {agentResult.repository || agentFile?.name || "Uploaded repository"}
                </strong>
                <span className="agent-summary-footnote">Source archive</span>
              </article>
              <article className="agent-summary-card">
                <span className="agent-summary-label">PYTHON FILES</span>
                <strong>{agentResult.python_files_used ?? "—"}</strong>
                <span className="agent-summary-footnote">Files used by the agent</span>
              </article>
              <article className="agent-summary-card">
                <span className="agent-summary-label">TOOLS REPORTED</span>
                <strong>{Array.isArray(agentResult.tools_used) ? agentResult.tools_used.length : 0}</strong>
                <span className="agent-summary-footnote">Workflow steps returned</span>
              </article>
            </div>

            <section className="agent-report-section agent-request-card">
              <div className="agent-section-heading">
                <span className="agent-section-icon">⌕</span>
                <div>
                  <span className="agent-section-kicker">ANALYSIS GOAL</span>
                  <h4>Your request</h4>
                </div>
              </div>
              <p>{agentResult.request || agentRequest}</p>
            </section>

            <section className="agent-report-section agent-answer-card">
              <div className="agent-section-heading">
                <span className="agent-section-icon agent-answer-icon">✦</span>
                <div>
                  <span className="agent-section-kicker">GENERATED RESPONSE</span>
                  <h4>Agent answer</h4>
                </div>
              </div>
              <div className="agent-answer-content">
                {agentResult.agent_answer || "The agent did not return an answer."}
              </div>
            </section>

            <section className="agent-report-section agent-tools-section">
              <div className="agent-section-heading agent-tools-heading">
                <span className="agent-section-icon">⟲</span>
                <div>
                  <span className="agent-section-kicker">EXECUTION TRACE</span>
                  <h4>Tools used</h4>
                  <p>Tools reported by the backend for this analysis.</p>
                </div>
              </div>
              {Array.isArray(agentResult.tools_used) && agentResult.tools_used.length > 0 ? (
                <div className="agent-tool-list">
                  {agentResult.tools_used.map((tool, index) => (
                    <div className="agent-tool-item" key={`${tool}-${index}`}>
                      <span className="agent-tool-step">{String(index + 1).padStart(2, "0")}</span>
                      <div className="agent-tool-copy">
                        <strong>{formatLabel(tool)}</strong>
                        <p>{getAgentToolDescription(tool)}</p>
                      </div>
                      <span className="agent-tool-status">Completed</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="agent-no-tools">
                  <strong>No tool trace returned</strong>
                  <p>The answer was received, but the backend response did not include a list of tools used.</p>
                </div>
              )}
              {agentResult.tool_call_limit !== undefined && (
                <p className="agent-limit-note">
                  Tool-call limit for this run: <strong>{agentResult.tool_call_limit}</strong>
                </p>
              )}
            </section>

            <details className="ai-raw-details agent-raw-details">
              <summary>Inspect raw response (technical details)</summary>
              <DataValue value={agentResult} />
            </details>
          </div>
        )}

        <button
          type="button"
          className="primary-button"
          onClick={() => setActivePage("Overview")}
        >
          Back to Overview
        </button>
      </section>
    );
  }

  // -----------------------------------------
  // Main Dashboard
  // -----------------------------------------
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">C</div>

          <div>
            <h2>CodeLens</h2>
            <p>Code Intelligence</p>
          </div>
        </div>

        <p className="menu-heading">WORKSPACE</p>

        <nav>
          {menuItems.map((item) => (
            <button
              key={item}
              className={`menu-item ${
                activePage === item ? "active" : ""
              }`}
              onClick={() => setActivePage(item)}
            >
              <span>{getIcon(item)}</span>
              {item}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot"></span>
          Backend connection
          <strong>
            {loading
              ? "Analyzing repository"
              : impactLoading
              ? "Analyzing change impact"
              : aiImpactLoading
              ? "Generating AI report"
              : askLoading
              ? "Answering codebase question"
              : agentLoading
              ? "Running agentic analysis"
              : "Ready to connect"}
          </strong>
        </div>
      </aside>

      <main className="main-content">
        {/* Website Header */}
        <header className="topbar">
          <div className="header-brand">
            <div className="brand-icon">C</div>

            <div className="header-brand-text">
              <h2>CodeLens</h2>
              <p>AI-Powered Code Intelligence</p>
            </div>
          </div>

          <div className="header-right">
            <div className="page-info">
              <p className="breadcrumb">
                Workspace / {activePage}
              </p>

              <h1>{activePage}</h1>
            </div>

            <div className="profile">
              <div className="avatar">B</div>
              <span>Developer</span>
            </div>
          </div>
        </header>

        {activePage === "Overview" ? (
          <Overview setActivePage={setActivePage} />
        ) : activePage === "Repository Analysis" ? (
          renderRepositoryAnalysis()
        ) : activePage === "Change Impact" ? (
          renderChangeImpact()
        ) : activePage === "AI Impact Report" ? (
          renderAIImpactReport()
        ) : activePage === "Ask Your Codebase" ? (
          renderAskCodebase()
        ) : activePage === "Agentic Analysis" ? (
          renderAgenticAnalysis()
        ) : (
          <section className="content-panel">
            <div className="panel-icon">
              {getIcon(activePage)}
            </div>

            <h2>{activePage}</h2>

            <p>
              This workspace is ready for the{" "}
              {activePage.toLowerCase()} feature. We'll connect
              it to your FastAPI backend next.
            </p>

            <button
              className="primary-button"
              onClick={() => setActivePage("Overview")}
            >
              Back to Overview
            </button>
          </section>
        )}
      </main>
    </div>
  );
}

// -----------------------------------------
// Icons
// -----------------------------------------
function getIcon(item) {
  const icons = {
    Overview: "⌂",
    "Repository Analysis": "▤",
    "Change Impact": "⌘",
    "AI Impact Report": "✧",
    "Ask Your Codebase": "◉",
    "Agentic Analysis": "✧",
  };

  return icons[item] || "•";
}

// -----------------------------------------
// Readable API response formatting
// -----------------------------------------
function getAgentToolDescription(tool) {
  const descriptions = {
    inspect_repository: "Lists Python files, functions, classes, and imports.",
    inspect_change_impact: "Finds direct and indirect functions affected by a target function change.",
    search_codebase: "Retrieves relevant code and answers a repository question.",
    create_impact_report: "Builds an AI-assisted report with potential risks and suggested tests.",
  };
  return descriptions[tool] || "A repository analysis tool was invoked by the agent.";
}

function formatLabel(key) {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function DataValue({ value }) {
  if (value === null || value === undefined) {
    return <span className="data-empty">—</span>;
  }

  if (typeof value === "boolean") {
    return (
      <span className={`data-badge ${value ? "yes" : "no"}`}>
        {value ? "Yes" : "No"}
      </span>
    );
  }

  if (typeof value !== "object") {
    return <span className="data-value">{String(value)}</span>;
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="data-empty">None</span>;
    }

    return (
      <div className="data-list">
        {value.map((item, index) => (
          <div className="data-list-item" key={index}>
            {typeof item === "object" && item !== null ? (
              <DataObject data={item} />
            ) : (
              <DataValue value={item} />
            )}
          </div>
        ))}
      </div>
    );
  }

  return <DataObject data={value} />;
}

function DataObject({ data }) {
  if (data === null || typeof data !== "object") {
    return <DataValue value={data} />;
  }

  return (
    <div className="data-object">
      {Object.entries(data).map(([key, value]) => (
        <div className="data-row" key={key}>
          <span className="data-label">{formatLabel(key)}</span>

          <div className="data-content">
            <DataValue value={value} />
          </div>
        </div>
      ))}
    </div>
  );
}

// -----------------------------------------
// Overview Dashboard
// -----------------------------------------
function Overview({ setActivePage }) {
  return (
    <>
      <section className="welcome-banner">
        <div>
          <span className="eyebrow">
            CODE INTELLIGENCE PLATFORM
          </span>

          <h2>
            Understand your code.
            <br />
            Predict every change.
          </h2>

          <p>
            Explore Python repositories, trace dependencies,
            and discover the impact of code changes with AI.
          </p>

          <button
            className="primary-button"
            onClick={() =>
              setActivePage("Repository Analysis")
            }
          >
            + Analyze Repository
          </button>
        </div>

        <div className="hero-art">
          <div className="orbit orbit-one"></div>
          <div className="orbit orbit-two"></div>
          <div className="hero-center">{"{ }"}</div>

          <span className="floating-code code-one">AST</span>
          <span className="floating-code code-two">RAG</span>
          <span className="floating-code code-three">AI</span>
        </div>
      </section>

      <div className="section-heading">
        <div>
          <h2>Workspace overview</h2>
          <p>Your code analysis tools at a glance</p>
        </div>

        <span className="live-label">
          <span className="status-dot"></span>
          Dashboard ready
        </span>
      </div>

      <section className="stats-grid">
        <StatCard
          label="Repositories Analyzed"
          value="—"
          icon="▤"
        />

        <StatCard
          label="Python Files"
          value="—"
          icon="⌘"
        />

        <StatCard
          label="Functions Detected"
          value="—"
          icon="ƒ"
        />

        <StatCard
          label="Impact Reports"
          value="—"
          icon="✧"
        />
      </section>

      <section className="tools-section">
        <h2>CodeLens tools</h2>

        <p className="section-description">
          Choose a tool to start exploring your codebase.
        </p>

        <div className="tools-grid">
          <ToolCard
            icon="▤"
            title="Repository Analysis"
            description="Upload a ZIP and inspect files, functions, classes, and dependencies."
            action="Open analysis"
            onClick={() =>
              setActivePage("Repository Analysis")
            }
          />

          <ToolCard
            icon="⌘"
            title="Change Impact"
            description="Trace direct and indirect callers affected by a function change."
            action="Analyze impact"
            onClick={() =>
              setActivePage("Change Impact")
            }
          />

          <ToolCard
            icon="✧"
            title="AI Impact Report"
            description="Generate change risks, evidence, and suggested tests with Gemini."
            action="View AI reports"
            onClick={() =>
              setActivePage("AI Impact Report")
            }
          />

          <ToolCard
            icon="◉"
            title="Ask Your Codebase"
            description="Ask natural-language questions and retrieve relevant code evidence."
            action="Ask a question"
            onClick={() =>
              setActivePage("Ask Your Codebase")
            }
          />
        </div>
      </section>
    </>
  );
}

function StatCard({ label, value, icon }) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <span>{label}</span>
        <span className="stat-icon">{icon}</span>
      </div>

      <h2>{value}</h2>

      <p>Waiting for repository analysis</p>
    </div>
  );
}

function ToolCard({
  icon,
  title,
  description,
  action,
  onClick,
}) {
  return (
    <article className="tool-card">
      <div className="tool-icon">{icon}</div>

      <h3>{title}</h3>

      <p>{description}</p>

      <button
        className="text-button"
        onClick={onClick}
      >
        {action} <span>→</span>
      </button>
    </article>
  );
}

export default App;