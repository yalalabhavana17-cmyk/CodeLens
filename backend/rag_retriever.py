
import ast
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def chunk_python_code(file_sources):
    """
    Split Python files into function, class, and module-level chunks.
    Preserve file paths and line numbers for evidence.
    """

    chunks = []

    for file_path, source_code in file_sources.items():
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            continue

        lines = source_code.splitlines()
        covered_lines = set()

        for node in ast.walk(tree):
            if not isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
            ):
                continue

            start_line = node.lineno
            end_line = node.end_lineno

            # Include decorators when present.
            if getattr(node, "decorator_list", None):
                start_line = min(
                    start_line,
                    *(decorator.lineno for decorator in node.decorator_list),
                )

            code_text = "\n".join(lines[start_line - 1:end_line])

            chunks.append({
                "file": file_path,
                "name": node.name,
                "kind": (
                    "class" if isinstance(node, ast.ClassDef)
                    else "function"
                ),
                "start_line": start_line,
                "end_line": end_line,
                "code": code_text,
            })

            covered_lines.update(range(start_line, end_line + 1))

        # Keep imports, constants, and other module-level code available.
        remaining = [
            (line_number, line)
            for line_number, line in enumerate(lines, start=1)
            if line_number not in covered_lines and line.strip()
        ]

        if remaining:
            chunks.append({
                "file": file_path,
                "name": "<module-level code>",
                "kind": "module",
                "start_line": remaining[0][0],
                "end_line": remaining[-1][0],
                "code": "\n".join(line for _, line in remaining),
            })

    return chunks


def retrieve_relevant_code(file_sources, question, top_k=5):
    """
    Retrieve the code chunks most relevant to a natural-language question.
    TF-IDF retrieval is lexical, not a deep semantic embedding model.
    """

    chunks = chunk_python_code(file_sources)

    if not chunks:
        return []

    documents = [
        f"{chunk['name']} {chunk['kind']} "
        f"{chunk['file']} {chunk['code']}"
        for chunk in chunks
    ]

    vectorizer = TfidfVectorizer(
        token_pattern=r"(?u)\b\w+\b",
        ngram_range=(1, 2),
    )

    try:
        document_vectors = vectorizer.fit_transform(documents)
        question_vector = vectorizer.transform([question])
    except ValueError:
        return []

    scores = cosine_similarity(
        question_vector,
        document_vectors,
    ).flatten()

    ranked_indices = scores.argsort()[::-1]

    results = []

    for index in ranked_indices:
        score = float(scores[index])

        # Don't return irrelevant chunks with zero similarity.
        if score <= 0:
            continue

        chunk = chunks[index]

        results.append({
            **chunk,
            "relevance_score": round(score, 4),
        })

        if len(results) >= top_k:
            break

    return results