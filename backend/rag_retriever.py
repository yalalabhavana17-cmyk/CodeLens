import ast
import hashlib
from collections import OrderedDict

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


_INDEX_CACHE = OrderedDict()
_MAX_CACHED_REPOSITORIES = 2


class RetrievalIndex:
    """Reusable TF-IDF index for one immutable repository snapshot."""

    def __init__(self, chunks, vectorizer, document_vectors):
        self.chunks = chunks
        self.vectorizer = vectorizer
        self.document_vectors = document_vectors


def chunk_python_code(file_sources):
    """Split Python files into function, class, and module-level chunks."""
    chunks = []

    for file_path, source_code in file_sources.items():
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            continue

        lines = source_code.splitlines()
        covered_lines = set()

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue

            start_line = node.lineno
            end_line = node.end_lineno

            if getattr(node, "decorator_list", None):
                start_line = min(start_line, *(decorator.lineno for decorator in node.decorator_list))

            code_text = "\n".join(lines[start_line - 1:end_line])
            chunks.append({
                "file": file_path,
                "name": node.name,
                "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                "start_line": start_line,
                "end_line": end_line,
                "code": code_text,
            })
            covered_lines.update(range(start_line, end_line + 1))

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


def build_retrieval_index(file_sources):
    """Parse and vectorize once; reuse a small cache across repeated uploads."""
    digest = hashlib.sha256()
    for path, source in sorted(file_sources.items()):
        digest.update(path.encode("utf-8", errors="replace"))
        digest.update(b"\\0")
        digest.update(source.encode("utf-8", errors="replace"))
        digest.update(b"\\0")
    cache_key = digest.hexdigest()

    cached = _INDEX_CACHE.get(cache_key)
    if cached is not None:
        _INDEX_CACHE.move_to_end(cache_key)
        return cached

    chunks = chunk_python_code(file_sources)
    if not chunks:
        index = RetrievalIndex([], None, None)
        _INDEX_CACHE[cache_key] = index
        return index

    documents = [
        f"{chunk['name']} {chunk['kind']} {chunk['file']} {chunk['code']}"
        for chunk in chunks
    ]
    vectorizer = TfidfVectorizer(
        token_pattern=r"(?u)\b\w+\b",
        ngram_range=(1, 2),
    )

    try:
        document_vectors = vectorizer.fit_transform(documents)
    except ValueError:
        index = RetrievalIndex([], None, None)
    else:
        index = RetrievalIndex(chunks, vectorizer, document_vectors)

    _INDEX_CACHE[cache_key] = index
    _INDEX_CACHE.move_to_end(cache_key)
    while len(_INDEX_CACHE) > _MAX_CACHED_REPOSITORIES:
        _INDEX_CACHE.popitem(last=False)
    return index


def retrieve_from_index(retrieval_index, question, top_k=5):
    """Run only query vectorization and ranking against a cached index."""
    if (
        not retrieval_index
        or not retrieval_index.chunks
        or retrieval_index.vectorizer is None
    ):
        return []

    try:
        question_vector = retrieval_index.vectorizer.transform([question])
    except ValueError:
        return []

    scores = cosine_similarity(
        question_vector,
        retrieval_index.document_vectors,
    ).flatten()

    ranked_indices = scores.argsort()[::-1]
    results = []

    for index in ranked_indices:
        score = float(scores[index])
        if score <= 0:
            continue

        results.append({
            **retrieval_index.chunks[index],
            "relevance_score": round(score, 4),
        })
        if len(results) >= top_k:
            break

    return results


def retrieve_relevant_code(file_sources, question, top_k=5, retrieval_index=None):
    """
    Retrieve relevant Python code using lexical TF-IDF.
    Pass a prebuilt index to avoid reparsing and refitting for each query.
    """
    index = retrieval_index or build_retrieval_index(file_sources)
    return retrieve_from_index(index, question, top_k=top_k)
