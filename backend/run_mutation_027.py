"""M-027 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-027", "rag_retriever.py", "chunk_python_code",
        "                start_line = min(start_line, *(decorator.lineno for decorator in node.decorator_list))\\n", "                start_line = max(start_line, *(decorator.lineno for decorator in node.decorator_list))\\n",
    )
