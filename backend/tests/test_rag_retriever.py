import unittest

from rag_retriever import build_retrieval_index, chunk_python_code, retrieve_from_index


class TestRagRetriever(unittest.TestCase):
    def test_respects_top_k_limit(self):
        sources = {
            "app.py": (
                "def alpha_token():\\n    return alpha_token_helper()\\n\\n"
                "def alpha_token_helper():\\n    return alpha_token()\\n"
            )
        }
        index = build_retrieval_index(sources)
        results = retrieve_from_index(index, "alpha_token", top_k=1)
        self.assertEqual(len(results), 1)

    def test_function_chunk_starts_at_decorator(self):
        sources = {
            "routes.py": (
                '@router.get("/items")\\n'
                "def list_items():\\n"
                "    return []\\n"
            )
        }
        chunks = chunk_python_code(sources)
        function_chunk = next(item for item in chunks if item["name"] == "list_items")
        self.assertEqual(function_chunk["start_line"], 1)
        self.assertEqual(function_chunk["end_line"], 3)


if __name__ == "__main__":
    unittest.main()
