import io
import unittest
import zipfile
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import agent
import dependency_analyzer
import main


SAMPLE_REPO = {
    "utils.py": (
        "def calculate_total(price, quantity):\n"
        "    return price * quantity\n"
    ),
    "app.py": (
        "from utils import calculate_total\n\n"
        "class ShoppingCart:\n"
        "    def checkout(self, price, quantity):\n"
        "        return calculate_total(price, quantity)\n\n"
        "def main():\n"
        "    cart = ShoppingCart()\n"
        "    return cart.checkout(100, 2)\n"
    ),
}


def _zip_bytes(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, code in files.items():
            archive.writestr(path, code)
    return buffer.getvalue()


class TestAgentWorkflowOptimization(unittest.TestCase):
    def test_tools_return_structured_evidence_with_zero_nested_gemini_calls(self):
        captured_tool_outputs = {}
        gemini_call_count = 0

        def fake_generate_content_with_retry(*, contents, model_name=None, config=None, **kwargs):
            nonlocal gemini_call_count
            gemini_call_count += 1

            self.assertEqual(
                config.automatic_function_calling.maximum_remote_calls,
                agent.MAX_TOOL_CALLS,
            )

            tools_by_name = {fn.__name__: fn for fn in config.tools}
            self.assertEqual(
                set(tools_by_name),
                {
                    "inspect_repository",
                    "inspect_change_impact",
                    "search_codebase",
                    "create_impact_report",
                },
            )

            # Simulate the outer agent invoking all four tools in one session.
            captured_tool_outputs["inspect_repository"] = tools_by_name["inspect_repository"]()
            captured_tool_outputs["inspect_change_impact"] = tools_by_name["inspect_change_impact"](
                "calculate_total"
            )
            captured_tool_outputs["search_codebase"] = tools_by_name["search_codebase"](
                "Where is calculate_total called?"
            )
            captured_tool_outputs["create_impact_report"] = tools_by_name["create_impact_report"](
                "calculate_total"
            )
            captured_tool_outputs["missing_report"] = tools_by_name["create_impact_report"](
                "does_not_exist"
            )

            return MagicMock(text="checkout calls calculate_total; main calls checkout.")

        with (
            patch("agent.generate_content_with_retry", side_effect=fake_generate_content_with_retry),
            patch(
                "agent.analyze_dependencies",
                wraps=dependency_analyzer.analyze_dependencies,
            ) as mock_dep,
            patch(
                "gemini_client.get_gemini_client",
                side_effect=AssertionError("Tools must not create or call a nested Gemini client"),
            ),
            patch(
                "codebase_qa.answer_codebase_question",
                side_effect=AssertionError("search_codebase must not call answer_codebase_question"),
            ),
            patch(
                "impact_ai.generate_ai_impact_report",
                side_effect=AssertionError("create_impact_report must not call generate_ai_impact_report"),
            ),
        ):
            result = agent.run_code_agent(
                SAMPLE_REPO,
                "What happens if calculate_total is modified?",
            )

        # Only the single outer generate_content_with_retry call should occur.
        self.assertEqual(gemini_call_count, 1)
        # analyze_dependencies must be computed once and reused across tools.
        self.assertEqual(mock_dep.call_count, 1)

        # Verify API response structure and tool trace.
        self.assertEqual(
            set(result.keys()),
            {"request", "agent_answer", "tools_used", "tool_call_limit", "performance"},
        )
        self.assertEqual(result["tool_call_limit"], 3)
        self.assertEqual(
            result["tools_used"],
            [
                "inspect_repository",
                "inspect_change_impact",
                "search_codebase",
                "create_impact_report",
                "create_impact_report",
            ],
        )

        # Verify search_codebase returned code evidence directly.
        search_out = captured_tool_outputs["search_codebase"]
        self.assertGreater(search_out["match_count"], 0)
        self.assertIn("code", search_out["retrieved_chunks"][0])

        # Verify create_impact_report returned static + source + RAG evidence directly.
        report_out = captured_tool_outputs["create_impact_report"]
        self.assertTrue(report_out["found"])
        self.assertEqual(report_out["static_impact"]["affected_count"], 2)
        self.assertTrue(report_out["source_evidence"]["definitions"])
        self.assertTrue(report_out["source_evidence"]["call_sites"])
        self.assertTrue(report_out["retrieved_chunks"])
        self.assertIn("code", report_out["retrieved_chunks"][0])

        # Missing target is reported cleanly without fabricating matches.
        missing_out = captured_tool_outputs["missing_report"]
        self.assertFalse(missing_out["found"])
        self.assertEqual(missing_out["source_evidence"]["definitions"], [])

    def test_agent_endpoint_preserves_response_contract(self):
        client = TestClient(main.app)

        def fake_outer_call(*, contents, model_name=None, config=None, **kwargs):
            tools_by_name = {fn.__name__: fn for fn in config.tools}
            tools_by_name["search_codebase"]("calculate_total")
            return MagicMock(text="calculate_total is defined in utils.py.")

        with patch("agent.generate_content_with_retry", side_effect=fake_outer_call):
            response = client.post(
                "/agent/analyze?request=Where+is+calculate_total+defined",
                files={"file": ("repo.zip", _zip_bytes(SAMPLE_REPO), "application/zip")},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["repository"], "repo.zip")
        self.assertEqual(payload["python_files_used"], 2)
        self.assertEqual(payload["tools_used"], ["search_codebase"])
        self.assertEqual(payload["tool_call_limit"], 3)
        self.assertIn("utils.py", payload["agent_answer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
