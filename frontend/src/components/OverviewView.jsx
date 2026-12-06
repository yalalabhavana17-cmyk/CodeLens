import FileDropzone from "./FileDropzone";
import {
  ArrowRightIcon,
  BotIcon,
  CheckCircleIcon,
  ClassIcon,
  FileCodeIcon,
  FolderTreeIcon,
  FunctionIcon,
  GitBranchIcon,
  MessageSquareIcon,
  SparklesIcon,
} from "./Icons";

export default function OverviewView({
  activeFile,
  onSelectFile,
  analysis,
  impactReport,
  aiImpactReport,
  loading,
  error,
  onAnalyzeRepository,
  setActivePage,
}) {
  const results = analysis?.results || [];
  const totalFunctions = analysis
    ? results.reduce((sum, item) => sum + (item.functions?.length || 0), 0)
    : null;
  const totalClasses = analysis
    ? results.reduce((sum, item) => sum + (item.classes?.length || 0), 0)
    : null;
  const totalDependencies = analysis
    ? (analysis.dependencies?.function_calls?.length || 0) +
      (analysis.dependencies?.import_dependencies?.length || 0)
    : null;
  const syntaxErrors = analysis
    ? results.filter((item) => Boolean(item.error)).length
    : 0;
  const unresolvedCount = analysis
    ? analysis.dependencies?.unresolved_calls?.length || 0
    : 0;

  const statusText = loading
    ? "Analyzing..."
    : analysis
      ? "Indexed"
      : activeFile
        ? "Archive ready"
        : "Waiting for ZIP";

  const tools = [
    {
      id: "Repository Analysis",
      icon: <FolderTreeIcon size={18} />,
      title: "Repository Analysis",
      description:
        "Browse the file tree, inspect AST function/class signatures, and review resolved & unresolved dependency edges.",
      action: "Open Explorer",
    },
    {
      id: "Change Impact",
      icon: <GitBranchIcon size={18} />,
      title: "Change Impact",
      description:
        "Visualize direct and indirect caller graphs, trace call-line paths, and surface unresolved dynamic calls.",
      action: "Trace Callers",
    },
    {
      id: "AI Impact Report",
      icon: <SparklesIcon size={18} />,
      title: "AI Impact Report",
      description:
        "Combine AST evidence and RAG snippets with Gemini to generate risk cards, confidence levels, and test ideas.",
      action: "Generate Report",
    },
    {
      id: "Ask Your Codebase",
      icon: <MessageSquareIcon size={18} />,
      title: "Ask Your Codebase",
      description:
        "Chat with your Python repository backed by TF-IDF retrieval and expandable source-line evidence.",
      action: "Open Q&A",
    },
    {
      id: "Agentic Analysis",
      icon: <BotIcon size={18} />,
      title: "Agentic Analysis",
      description:
        "Run a bounded multi-tool Gemini agent that inspects structure, traces impact, and synthesizes evidence.",
      action: "Launch Agent",
    },
  ];

  return (
    <div className="view-stack">
      <section className="panel overview-hero">
        <div className="overview-hero-copy">
          <div className="eyebrow-row">
            <span className="eyebrow">CODELENS WORKSPACE</span>
            <span className={`status-pill ${analysis ? "ok" : ""}`}>
              <span className="dot" />
              {statusText}
            </span>
          </div>
          <h2>Static AST Call Graphs + Agentic RAG for Python</h2>
          <p className="muted-copy">
            Upload a Python repository ZIP once to index files, inspect dependencies,
            visualize change impact, and run evidence-grounded Gemini analysis across every tab.
          </p>
        </div>

        <div className="overview-upload-box">
          <FileDropzone
            file={activeFile}
            onFileSelect={onSelectFile}
            label=""
            hint="Drop a Python .zip archive or click to browse (max 10 MB)"
          />
          <div className="overview-upload-actions">
            <button
              type="button"
              className="btn-primary"
              onClick={onAnalyzeRepository}
              disabled={loading || !activeFile}
            >
              {loading ? "Analyzing Repository..." : "Analyze Repository"}
            </button>
            {analysis && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setActivePage("Repository Analysis")}
              >
                Inspect Files <ArrowRightIcon size={14} />
              </button>
            )}
          </div>
          {error && (
            <p className="alert-error" role="alert">
              {error}
            </p>
          )}
        </div>
      </section>

      <section className="stats-grid-5">
        <StatCard
          label="Python Files"
          value={analysis ? analysis.python_files_analyzed : "—"}
          sub={
            analysis
              ? `${analysis.skipped_files ?? 0} non-Python/ignored skipped`
              : "Run repository analysis"
          }
          icon={<FileCodeIcon size={16} />}
        />
        <StatCard
          label="Functions"
          value={totalFunctions ?? "—"}
          sub={analysis ? "Top-level, async & methods" : "Awaiting AST parse"}
          icon={<FunctionIcon size={16} />}
        />
        <StatCard
          label="Classes"
          value={totalClasses ?? "—"}
          sub={analysis ? "Class definitions detected" : "Awaiting AST parse"}
          icon={<ClassIcon size={16} />}
        />
        <StatCard
          label="Dependencies"
          value={totalDependencies ?? "—"}
          sub={
            analysis
              ? `${analysis.dependencies?.function_calls?.length || 0} calls · ${analysis.dependencies?.import_dependencies?.length || 0} imports`
              : "Call & import edges"
          }
          icon={<GitBranchIcon size={16} />}
        />
        <StatCard
          label="Analysis Status"
          value={analysis ? "Ready" : "Idle"}
          sub={
            analysis
              ? `${unresolvedCount} unresolved call(s)${
                  syntaxErrors ? ` · ${syntaxErrors} syntax error(s)` : ""
                }`
              : impactReport || aiImpactReport
                ? "Impact data available"
                : "No repository analyzed yet"
          }
          icon={<CheckCircleIcon size={16} />}
          highlight={Boolean(analysis)}
        />
      </section>

      {analysis && (
        <section className="panel repo-summary-panel">
          <div className="panel-header-row">
            <div>
              <span className="eyebrow">ACTIVE REPOSITORY SUMMARY</span>
              <h3>{analysis.repository}</h3>
            </div>
            <div className="summary-badges">
              <span className="meta-chip">
                {analysis.dependencies?.function_calls?.length || 0} resolved calls
              </span>
              <span className={`meta-chip ${unresolvedCount > 0 ? "warn" : ""}`}>
                {unresolvedCount} unresolved calls
              </span>
              {impactReport?.target_function && (
                <span className="meta-chip accent">
                  Last target: {impactReport.target_function}
                </span>
              )}
            </div>
          </div>
          <div className="summary-file-pills">
            {results.map((item) => (
              <button
                type="button"
                key={item.file}
                className={`file-pill ${item.error ? "error" : ""}`}
                onClick={() => setActivePage("Repository Analysis")}
              >
                <FileCodeIcon size={13} />
                <span>{item.file}</span>
                <small>
                  {item.error
                    ? "Syntax error"
                    : `${item.functions?.length || 0}f · ${item.classes?.length || 0}c`}
                </small>
              </button>
            ))}
          </div>
        </section>
      )}

      <section className="view-section">
        <div className="section-title-row">
          <div>
            <h3>Analysis Modules</h3>
            <p className="muted-copy">
              Select a workspace view to explore structure, impact graphs, or AI-assisted analysis.
            </p>
          </div>
        </div>
        <div className="tools-grid-ide">
          {tools.map((tool) => (
            <article className="tool-card-ide" key={tool.id}>
              <div className="tool-card-top">
                <span className="tool-icon-box">{tool.icon}</span>
                <h4>{tool.title}</h4>
              </div>
              <p>{tool.description}</p>
              <button
                type="button"
                className="btn-link"
                onClick={() => setActivePage(tool.id)}
              >
                {tool.action} <ArrowRightIcon size={14} />
              </button>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

function StatCard({ label, value, sub, icon, highlight = false }) {
  return (
    <div className={`stat-card-ide ${highlight ? "highlight" : ""}`}>
      <div className="stat-card-head">
        <span>{label}</span>
        <span className="stat-icon-box">{icon}</span>
      </div>
      <div className="stat-card-value">{value}</div>
      <div className="stat-card-sub">{sub}</div>
    </div>
  );
}
