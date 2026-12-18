import unittest

from dependency_analyzer import analyze_dependencies


class TestAmbiguousCallbackResolution(unittest.TestCase):
    def test_ambiguous_callback_argument_remains_unresolved(self):
        sources = {
            "first.py": "def handler():\\n    return 'first'\\n",
            "second.py": "def handler():\\n    return 'second'\\n",
            "runner.py": (
                "def execute(callback):\\n    return callback()\\n\\n"
                "def start():\\n    return execute(handler)\\n"
            ),
        }
        dependencies = analyze_dependencies(sources)
        callback_edges = [
            edge for edge in dependencies["function_calls"]
            if edge.get("resolution_reason") == "callback_argument"
        ]
        unresolved_callbacks = [
            call for call in dependencies["unresolved_calls"]
            if call.get("called_name") == "callback"
        ]
        self.assertEqual(callback_edges, [])
        self.assertEqual(len(unresolved_callbacks), 1)
        self.assertEqual(
            unresolved_callbacks[0]["status"], "ambiguous_or_unresolved"
        )


if __name__ == "__main__":
    unittest.main()
