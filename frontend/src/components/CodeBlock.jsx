const PYTHON_KEYWORDS = new Set([
  "and",
  "as",
  "assert",
  "async",
  "await",
  "break",
  "class",
  "continue",
  "def",
  "del",
  "elif",
  "else",
  "except",
  "False",
  "finally",
  "for",
  "from",
  "global",
  "if",
  "import",
  "in",
  "is",
  "lambda",
  "None",
  "nonlocal",
  "not",
  "or",
  "pass",
  "raise",
  "return",
  "True",
  "try",
  "while",
  "with",
  "yield",
]);

const TOKEN_REGEX =
  /(#.*$)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(@[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_]\w*\b)/gm;

function tokenizePythonLine(line) {
  const tokens = [];
  let lastIndex = 0;
  let expectDefName = false;

  TOKEN_REGEX.lastIndex = 0;
  let match;

  while ((match = TOKEN_REGEX.exec(line)) !== null) {
    if (match.index > lastIndex) {
      tokens.push({
        type: "plain",
        text: line.slice(lastIndex, match.index),
      });
    }

    const [full, comment, str, decorator, number, ident] = match;

    if (comment) {
      tokens.push({ type: "comment", text: full });
      expectDefName = false;
    } else if (str) {
      tokens.push({ type: "string", text: full });
      expectDefName = false;
    } else if (decorator) {
      tokens.push({ type: "decorator", text: full });
      expectDefName = false;
    } else if (number) {
      tokens.push({ type: "number", text: full });
      expectDefName = false;
    } else if (ident) {
      if (expectDefName) {
        tokens.push({ type: "symbol", text: full });
        expectDefName = false;
      } else if (PYTHON_KEYWORDS.has(full)) {
        tokens.push({ type: "keyword", text: full });
        expectDefName = full === "def" || full === "class";
      } else if (full === "self" || full === "cls") {
        tokens.push({ type: "self", text: full });
      } else {
        tokens.push({ type: "ident", text: full });
      }
    }

    lastIndex = TOKEN_REGEX.lastIndex;
  }

  if (lastIndex < line.length) {
    tokens.push({ type: "plain", text: line.slice(lastIndex) });
  }

  return tokens;
}

export default function CodeBlock({
  code = "",
  startLine = 1,
  title = "",
  badge = "",
  showLineNumbers = true,
}) {
  const text = String(code ?? "");
  const lines = text.split(/\r?\n/);

  return (
    <div className="code-block">
      {(title || badge) && (
        <div className="code-block-header">
          <span className="code-block-title">{title}</span>
          {badge && <span className="code-block-badge">{badge}</span>}
        </div>
      )}
      <pre className="code-block-pre">
        <code>
          {lines.map((line, index) => {
            // Preserve pre-numbered snippets such as "12: def foo():" when detected.
            const preNumbered = /^\s*(\d+):\s?(.*)$/.exec(line);
            const displayLineNumber = preNumbered
              ? preNumbered[1]
              : startLine + index;
            const lineContent = preNumbered ? preNumbered[2] : line;
            const tokens = tokenizePythonLine(lineContent);

            return (
              <div className="code-line" key={index}>
                {showLineNumbers && (
                  <span className="code-line-num">{displayLineNumber}</span>
                )}
                <span className="code-line-text">
                  {tokens.length > 0
                    ? tokens.map((tok, tokIndex) => (
                        <span className={`tok-${tok.type}`} key={tokIndex}>
                          {tok.text}
                        </span>
                      ))
                    : " "}
                </span>
              </div>
            );
          })}
        </code>
      </pre>
    </div>
  );
}
