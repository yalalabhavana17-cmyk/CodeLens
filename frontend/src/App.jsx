import { useEffect, useMemo, useState } from "react";
import "./App.css";
import AgenticAnalysisView from "./components/AgenticAnalysisView";
import AiImpactReportView from "./components/AiImpactReportView";
import AskCodebaseView from "./components/AskCodebaseView";
import ChangeImpactView from "./components/ChangeImpactView";
import GATv2PreviewView from "./components/GATv2PreviewView";
import { NavIcon } from "./components/Icons";
import OverviewView from "./components/OverviewView";
import RepositoryAnalysisView from "./components/RepositoryAnalysisView";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";
async function apiFetch(url, options = {}) {
 const headers = new Headers(options.headers || {});
 const token = sessionStorage.getItem("codelens_session");
 if (token) headers.set("Authorization", "Bearer " + token);
 return fetch(url, { ...options, headers });
}

const MENU_ITEMS = [
  "Overview",
  "Repository Analysis",
  "Change Impact",
  "AI Impact Report",
  "Ask Your Codebase",
  "Agentic Analysis",
  "GATv2 Preview",
];

function validateZipFile(file, emptyMessage) {
  if (!file) return emptyMessage;
  if (!file.name.toLowerCase().endsWith(".zip")) {
    return "Please select a valid ZIP file.";
  }
  return "";
}

async function parseErrorResponse(response, fallbackMessage) {
  const responseText = await response.text();
  let data;
  try {
    data = responseText ? JSON.parse(responseText) : {};
  } catch {
    data = { detail: responseText || fallbackMessage };
  }
  return data.detail || fallbackMessage;
}

function App() {
  const [activePage, setActivePage] = useState("Overview");
  const [session, setSession] = useState(() => sessionStorage.getItem("codelens_session") || "");
  const [currentUser, setCurrentUser] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem("codelens_user") || "null"); } catch { return null; }
  });
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  useEffect(() => {
    if (!session) return;
    apiFetch(API_BASE_URL + "/auth/me")
      .then(async (response) => {
        if (!response.ok) throw new Error("Session expired");
        const data = await response.json();
        setCurrentUser(data.user);
        sessionStorage.setItem("codelens_user", JSON.stringify(data.user));
      })
      .catch(() => {
        sessionStorage.removeItem("codelens_session");
        sessionStorage.removeItem("codelens_user");
        setSession("");
        setCurrentUser(null);
      });
  }, [session]);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return;
    let cancelled = false;
    const initializeGoogleSignIn = () => {
      if (cancelled || !window.google?.accounts?.id) return;
      window.google.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: async ({ credential }) => {
        setAuthLoading(true); setAuthError("");
        try {
          const response = await fetch(API_BASE_URL + "/auth/google", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ credential }) });
          const data = await response.json();
          if (!response.ok) throw new Error(data.detail || "Google sign-in failed.");
          sessionStorage.setItem("codelens_session", data.access_token);
          sessionStorage.setItem("codelens_user", JSON.stringify(data.user));
          setSession(data.access_token); setCurrentUser(data.user);
        } catch (error) { setAuthError(error.message || "Unable to sign in."); }
        finally { setAuthLoading(false); }
      }});
      const button = document.getElementById("google-signin-button");
      if (button) { button.innerHTML = ""; window.google.accounts.id.renderButton(button, { theme: "filled_black", size: "large", shape: "rectangular", text: "continue_with", width: 280 }); }
    };
    if (window.google?.accounts?.id) {
      initializeGoogleSignIn();
    } else {
      let script = document.querySelector('script[data-codelens-google="true"]');
      if (!script) {
        script = document.createElement("script");
        script.src = "https://accounts.google.com/gsi/client";
        script.async = true;
        script.defer = true;
        script.dataset.codelensGoogle = "true";
        document.head.appendChild(script);
      }
      script.addEventListener("load", initializeGoogleSignIn, { once: true });
    }
    return () => { cancelled = true; };
  }, [session]);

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
  const [aiTargetFunction, setAiTargetFunction] = useState("calculate_total");
  const [aiImpactReport, setAiImpactReport] = useState(null);
  const [aiImpactLoading, setAiImpactLoading] = useState(false);
  const [aiImpactError, setAiImpactError] = useState("");

  // Ask Your Codebase state
  const [askFile, setAskFile] = useState(null);
  const [askQuestion, setAskQuestion] = useState("");
  const [askMessages, setAskMessages] = useState([]);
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
  const [agentMode, setAgentMode] = useState("quick");

  // Collect detected function/method names from the latest Repository Analysis
  // to offer quick-select chips in Change Impact and AI Impact Report.
  const detectedSymbols = useMemo(() => {
    const defs = analysis?.dependencies?.definitions || {};
    const names = [];
    for (const entries of Object.values(defs)) {
      for (const item of entries) {
        if (item.type === "function") {
          names.push(item.qualified_name || item.name);
        }
      }
    }
    return [...new Set(names)];
  }, [analysis]);

  function handleSelectWorkspaceZip(file) {
    setSelectedFile(file);
    setAnalysis(null);
    setError("");

    setImpactFile(file);
    setImpactReport(null);
    setImpactError("");

    setAiImpactFile(file);
    setAiImpactReport(null);
    setAiImpactError("");

    setAskFile(file);
    setAskMessages([]);
    setAskError("");

    setAgentFile(file);
    setAgentResult(null);
    setAgentError("");
  }

  // -----------------------------------------
  // Repository Analysis
  // -----------------------------------------
  async function handleAnalyzeRepository() {
    const fileError = validateZipFile(
      selectedFile,
      "Please select a ZIP file first."
    );
    if (fileError) {
      setError(fileError);
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);

    setLoading(true);
    setError("");
    setAnalysis(null);

    try {
      const response = await apiFetch(`${API_BASE_URL}/analyze-repository`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const detail = await parseErrorResponse(
          response,
          "Repository analysis failed."
        );
        throw new Error(detail);
      }

      const data = await response.json();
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

  // -----------------------------------------
  // Change Impact Analysis
  // -----------------------------------------
  async function handleAnalyzeImpact() {
    const fileError = validateZipFile(
      impactFile,
      "Please select a repository ZIP file."
    );
    if (fileError) {
      setImpactError(fileError);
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

      const response = await apiFetch(
        `${API_BASE_URL}/analyze-impact?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      if (!response.ok) {
        const detail = await parseErrorResponse(
          response,
          "Change impact analysis failed."
        );
        throw new Error(detail);
      }

      const data = await response.json();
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

  // -----------------------------------------
  // AI Impact Report using Gemini
  // -----------------------------------------
  async function handleGenerateAIImpactReport() {
    const fileError = validateZipFile(
      aiImpactFile,
      "Please select a repository ZIP file."
    );
    if (fileError) {
      setAiImpactError(fileError);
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

      const response = await apiFetch(
        `${API_BASE_URL}/analyze-impact-ai?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      if (!response.ok) {
        const detail = await parseErrorResponse(
          response,
          "AI impact report generation failed."
        );
        throw new Error(detail);
      }

      const data = await response.json();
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

  // -----------------------------------------
  // Ask Your Codebase
  // -----------------------------------------
  async function handleAskCodebase() {
    const fileError = validateZipFile(
      askFile,
      "Please select a repository ZIP file."
    );
    if (fileError) {
      setAskError(fileError);
      return;
    }

    if (!askQuestion.trim()) {
      setAskError("Please enter a question about your codebase.");
      return;
    }

    const submittedQuestion = askQuestion.trim();
    const formData = new FormData();
    formData.append("file", askFile);

    setAskLoading(true);
    setAskError("");

    try {
      const query = new URLSearchParams({
        question: submittedQuestion,
      });

      const response = await apiFetch(
        `${API_BASE_URL}/ask-codebase?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      if (!response.ok) {
        const detail = await parseErrorResponse(
          response,
          "Failed to answer the codebase question."
        );
        throw new Error(detail);
      }

      const data = await response.json();
      setAskMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-${prev.length}`,
          ...data,
        },
      ]);
      setAskQuestion("");
    } catch (err) {
      setAskError(
        err.message ||
          "Could not connect to the FastAPI backend. Check that it is running."
      );
    } finally {
      setAskLoading(false);
    }
  }

  // -----------------------------------------
  // Agentic Analysis
  // -----------------------------------------
  async function handleAgentAnalysis() {
    const fileError = validateZipFile(
      agentFile,
      "Please select a repository ZIP file."
    );
    if (fileError) {
      setAgentError(fileError);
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

      const response = await apiFetch(
        `${API_BASE_URL}/${agentMode === "quick" ? "quick-analyze" : "agent/analyze"}?${query.toString()}`,
        {
          method: "POST",
          body: formData,
        }
      );

      if (!response.ok) {
        const detail = await parseErrorResponse(
          response,
          "Agentic analysis failed."
        );
        throw new Error(`HTTP ${response.status}: ${detail}`);
      }

      const data = await response.json();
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

  function handleSignOut() {
    sessionStorage.removeItem("codelens_session"); sessionStorage.removeItem("codelens_user");
    setSession(""); setCurrentUser(null); setActivePage("Overview");
  }
  if (!session || !currentUser) return (
    <div className="auth-screen"><section className="auth-panel">
      <div className="ide-brand-mark auth-mark">CL</div>
      <p className="eyebrow">AGENTIC RAG &amp; IMPACT ANALYSIS</p><h1>Welcome to CodeLens</h1>
      <p className="muted-copy">Sign in with Google to analyze repositories and access your private analysis history.</p>
      {!GOOGLE_CLIENT_ID ? <p className="auth-error">Set VITE_GOOGLE_CLIENT_ID in the frontend environment to enable sign-in.</p> : <div id="google-signin-button" className="google-signin-button" />}
      {authLoading && <p className="muted-copy">Signing you in…</p>}
      {authError && <p className="auth-error">{authError}</p>}
    </section></div>
  );

  const isBusy =
    loading || impactLoading || aiImpactLoading || askLoading || agentLoading;

  const statusMessage = loading
    ? "Analyzing repository"
    : impactLoading
      ? "Tracing change impact"
      : aiImpactLoading
        ? "Generating AI report"
        : askLoading
          ? "Answering codebase question"
          : agentLoading
            ? "Running agentic analysis"
            : analysis
              ? `Indexed: ${analysis.repository}`
              : "Backend ready";

  return (
    <div className="ide-shell">
      <aside className="ide-sidebar">
        <div className="ide-brand">
          <div className="ide-brand-mark">CL</div>
          <div>
            <h2>CodeLens</h2>
            <p>Agentic RAG &amp; Impact</p>
          </div>
        </div>

        <span className="sidebar-section-label">WORKSPACE</span>

        <nav className="ide-nav" aria-label="Workspace sections">
          {MENU_ITEMS.map((item) => (
            <button
              type="button"
              key={item}
              className={`ide-nav-item ${activePage === item ? "active" : ""}`}
              onClick={() => setActivePage(item)}
            >
              <span className="ide-nav-icon">
                <NavIcon page={item} size={18} />
              </span>
              <span>{item}</span>
            </button>
          ))}
        </nav>

        <div className="ide-sidebar-footer">
          <div className="sidebar-status-row">
            <span className={`dot ${isBusy ? "busy" : analysis ? "ok" : ""}`} />
            <span>{isBusy ? "Processing" : "Status"}</span>
          </div>
          <strong title={statusMessage}>{statusMessage}</strong>
        </div>
      </aside>

      <div className="ide-main">
        <header className="ide-topbar">
          <div className="topbar-left">
            <span className="topbar-breadcrumb">Workspace / {activePage}</span>
            <h1>{activePage}</h1>
          </div>

          <div className="topbar-right">
            {selectedFile && (
              <span className="topbar-repo-chip" title={selectedFile.name}>
                Archive: <code>{selectedFile.name}</code>
              </span>
            )}
            <div className="topbar-user">
              {currentUser.picture ? <img className="user-avatar user-photo" src={currentUser.picture} alt="" /> : <span className="user-avatar">{(currentUser.name || "U").slice(0, 1).toUpperCase()}</span>}
              <span>{currentUser.name || currentUser.email}</span>
              <button type="button" className="signout-button" onClick={handleSignOut}>Sign out</button>
            </div>
          </div>
        </header>

        <main className="ide-workspace">
          {activePage === "Overview" && (
            <OverviewView
              activeFile={selectedFile}
              onSelectFile={handleSelectWorkspaceZip}
              analysis={analysis}
              impactReport={impactReport}
              aiImpactReport={aiImpactReport}
              loading={loading}
              error={error}
              onAnalyzeRepository={handleAnalyzeRepository}
              setActivePage={setActivePage}
            />
          )}

          {activePage === "Repository Analysis" && (
            <RepositoryAnalysisView
              file={selectedFile}
              onSelectFile={(f) => {
                setSelectedFile(f);
                setAnalysis(null);
                setError("");
              }}
              analysis={analysis}
              loading={loading}
              error={error}
              onAnalyze={handleAnalyzeRepository}
              onInspectFunctionImpact={(fnName) => {
                setTargetFunction(fnName);
                setAiTargetFunction(fnName);
                if (!impactFile && selectedFile) setImpactFile(selectedFile);
                if (!aiImpactFile && selectedFile) setAiImpactFile(selectedFile);
                setActivePage("Change Impact");
              }}
            />
          )}

          {activePage === "Change Impact" && (
            <ChangeImpactView
              file={impactFile}
              onSelectFile={(f) => {
                setImpactFile(f);
                setImpactReport(null);
                setImpactError("");
              }}
              targetFunction={targetFunction}
              onTargetChange={(value) => {
                setTargetFunction(value);
                setImpactReport(null);
                setImpactError("");
              }}
              suggestedFunctions={detectedSymbols}
              impactReport={impactReport}
              loading={impactLoading}
              error={impactError}
              onAnalyzeImpact={handleAnalyzeImpact}
            />
          )}

          {activePage === "AI Impact Report" && (
            <AiImpactReportView
              file={aiImpactFile}
              onSelectFile={(f) => {
                setAiImpactFile(f);
                setAiImpactReport(null);
                setAiImpactError("");
              }}
              targetFunction={aiTargetFunction}
              onTargetChange={(value) => {
                setAiTargetFunction(value);
                setAiImpactReport(null);
                setAiImpactError("");
              }}
              suggestedFunctions={detectedSymbols}
              aiImpactReport={aiImpactReport}
              loading={aiImpactLoading}
              error={aiImpactError}
              onGenerate={handleGenerateAIImpactReport}
            />
          )}

          {activePage === "Ask Your Codebase" && (
            <AskCodebaseView
              file={askFile}
              onSelectFile={(f) => {
                setAskFile(f);
                setAskMessages([]);
                setAskError("");
              }}
              question={askQuestion}
              onQuestionChange={(value) => {
                setAskQuestion(value);
                setAskError("");
              }}
              messages={askMessages}
              loading={askLoading}
              error={askError}
              onAsk={handleAskCodebase}
              onClearMessages={() => {
                setAskMessages([]);
                setAskError("");
              }}
            />
          )}

          {activePage === "GATv2 Preview" && (
            <GATv2PreviewView
              file={selectedFile}
              onSelectFile={(f) => {
                setSelectedFile(f);
                setAnalysis(null);
                setError("");
              }}
            />
          )}

          {activePage === "Agentic Analysis" && (
            <AgenticAnalysisView
              file={agentFile}
              onSelectFile={(f) => {
                setAgentFile(f);
                setAgentResult(null);
                setAgentError("");
              }}
              requestText={agentRequest}
              onRequestChange={(value) => {
                setAgentRequest(value);
                setAgentResult(null);
                setAgentError("");
              }}
              agentResult={agentResult}
              loading={agentLoading}
              error={agentError}
              onRunAgent={handleAgentAnalysis}
              mode={agentMode}
              onModeChange={(mode) => {
                setAgentMode(mode);
                setAgentResult(null);
                setAgentError("");
              }}
            />
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
