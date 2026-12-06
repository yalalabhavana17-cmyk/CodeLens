import { DataValue } from "./DataInspector";
import FileDropzone from "./FileDropzone";
import {
  BotIcon,
  FileCodeIcon,
  MessageSquareIcon,
  SendIcon,
} from "./Icons";

const EXAMPLE_QUESTIONS = [
  "Where is calculate_total defined and called?",
  "How does ShoppingCart.checkout work?",
  "Which modules import helper functions?",
];

export default function AskCodebaseView({
  file,
  onSelectFile,
  question,
  onQuestionChange,
  messages,
  loading,
  error,
  onAsk,
  onClearMessages,
}) {
  return (
    <div className="view-stack">
      <section className="panel control-bar-panel">
        <div className="panel-title-group">
          <h2>Ask Your Codebase</h2>
          <p className="muted-copy">
            Ask natural-language questions grounded in TF-IDF AST chunk retrieval and inspect the supporting source evidence.
          </p>
        </div>

        <FileDropzone
          file={file}
          onFileSelect={onSelectFile}
          label="Repository ZIP"
          compact
        />
      </section>

      <section className="panel chat-shell">
        <div className="chat-header">
          <div className="chat-header-title">
            <MessageSquareIcon size={16} />
            <span>Codebase Q&amp;A Thread</span>
            {file && <span className="meta-chip">{file.name}</span>}
          </div>
          {messages.length > 0 && (
            <button
              type="button"
              className="btn-ghost btn-sm"
              onClick={onClearMessages}
            >
              Clear Thread
            </button>
          )}
        </div>

        <div className="chat-thread">
          {messages.length === 0 ? (
            <div className="chat-empty-state">
              <BotIcon size={24} />
              <h4>Ask a question about your uploaded Python repository</h4>
              <p>
                CodeLens retrieves the top-5 most relevant AST chunks (functions, classes, or module blocks) and prompts Gemini to answer strictly from that evidence.
              </p>
              <div className="quick-chips centered">
                {EXAMPLE_QUESTIONS.map((sample) => (
                  <button
                    type="button"
                    key={sample}
                    className="chip-button"
                    onClick={() => onQuestionChange(sample)}
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div className="chat-turn" key={msg.id}>
                <div className="chat-bubble chat-user">
                  <div className="chat-role">You</div>
                  <p>{msg.question}</p>
                </div>

                <div className="chat-bubble chat-assistant">
                  <div className="chat-role-row">
                    <span className="chat-role assistant">
                      <BotIcon size={14} /> CodeLens Assistant
                    </span>
                    <span className="muted-inline">
                      {msg.repository} · {msg.python_files_used} file(s) indexed
                    </span>
                  </div>

                  <div className="chat-answer-text">{msg.answer}</div>

                  <div className="chat-evidence-block">
                    <span className="sub-label">
                      Retrieved Code Evidence ({msg.retrieved_chunks?.length || 0})
                    </span>
                    {Array.isArray(msg.retrieved_chunks) &&
                    msg.retrieved_chunks.length > 0 ? (
                      <div className="chunk-list">
                        {msg.retrieved_chunks.map((chunk, idx) => (
                          <details
                            className="evidence-drawer"
                            key={idx}
                            open={idx === 0}
                          >
                            <summary>
                              <FileCodeIcon size={14} />
                              <code>{chunk.name || `Chunk ${idx + 1}`}</code>
                              {chunk.kind && (
                                <span className="badge badge-neutral">{chunk.kind}</span>
                              )}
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
                    ) : (
                      <p className="muted-copy">
                        No matching code chunks were retrieved for this question.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            ))
          )}

          {loading && (
            <div className="chat-loading">
              <span className="spinner-dot" /> Retrieving AST chunks and querying Gemini...
            </div>
          )}
        </div>

        {error && (
          <p className="alert-error" role="alert">
            {error}
          </p>
        )}

        <form
          className="chat-composer"
          onSubmit={(e) => {
            e.preventDefault();
            onAsk();
          }}
        >
          <textarea
            rows={2}
            className="text-input chat-textarea"
            value={question}
            placeholder="Ask about a function, class, import, or module behavior..."
            onChange={(e) => onQuestionChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                onAsk();
              }
            }}
          />
          <button
            type="submit"
            className="btn-primary chat-send-btn"
            disabled={loading || !file}
          >
            <SendIcon size={15} /> {loading ? "Asking..." : "Send"}
          </button>
        </form>
      </section>
    </div>
  );
}
