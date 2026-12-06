import io
import os
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from google.genai import errors

import gemini_client
import main


def _make_sample_zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "utils.py",
            "def calculate_total(price, quantity):\n    return price * quantity\n",
        )
        archive.writestr(
            "app.py",
            (
                "from utils import calculate_total\n\n"
                "def checkout(price, quantity):\n"
                "    return calculate_total(price, quantity)\n"
            ),
        )
    return buffer.getvalue()


class TestGeminiClientConfigurationAndErrors(unittest.TestCase):
    def test_imports_and_static_endpoints_work_without_api_key(self):
        backend_dir = Path(__file__).resolve().parent.parent
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k != "GEMINI_API_KEY"
        }
        clean_env["GEMINI_API_KEY"] = ""

        script = (
            "import io, zipfile\n"
            "from fastapi.testclient import TestClient\n"
            "import main, agent, codebase_qa, impact_ai, gemini_client\n"
            "buf = io.BytesIO()\n"
            "with zipfile.ZipFile(buf, 'w') as z:\n"
            "    z.writestr('utils.py', 'def add(a, b):\\n    return a + b\\n')\n"
            "    z.writestr('app.py', 'from utils import add\\ndef run():\\n    return add(1, 2)\\n')\n"
            "client = TestClient(main.app)\n"
            "r1 = client.post('/analyze-repository', files={'file': ('repo.zip', buf.getvalue(), 'application/zip')})\n"
            "r2 = client.post('/analyze-impact?target_function=add', files={'file': ('repo.zip', buf.getvalue(), 'application/zip')})\n"
            "assert r1.status_code == 200, r1.text\n"
            "assert r2.status_code == 200, r2.text\n"
            "assert r2.json()['impact_report']['affected_count'] == 1\n"
            "print('STATIC_OK')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(backend_dir),
            env=clean_env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("STATIC_OK", proc.stdout)

    def test_missing_api_key_raises_config_error_lazily(self):
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}),
            patch.object(gemini_client, "_ENV_LOADED", True),
        ):
            with self.assertRaises(gemini_client.GeminiConfigError) as ctx:
                gemini_client.get_gemini_client()
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertIn("GEMINI_API_KEY", ctx.exception.user_message)

    def test_429_quota_exhaustion_is_not_retried(self):
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = errors.ClientError(
            429,
            {
                "error": {
                    "code": 429,
                    "status": "RESOURCE_EXHAUSTED",
                    "message": (
                        "You exceeded your current quota, please check your plan "
                        "and billing details."
                    ),
                }
            },
        )

        with self.assertRaises(gemini_client.GeminiQuotaError) as ctx:
            gemini_client.generate_content_with_retry(
                contents="hello",
                model_name="gemini-flash-latest",
                client=mock_client,
                max_attempts=3,
            )

        self.assertEqual(mock_client.models.generate_content.call_count, 1)
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertIn("quota", ctx.exception.user_message.lower())

    def test_429_temporary_rate_limit_retries_once_at_most(self):
        mock_client = MagicMock()
        rate_err = errors.ClientError(
            429,
            {
                "error": {
                    "code": 429,
                    "status": "RESOURCE_EXHAUSTED",
                    "message": "Rate limit exceeded (RPM). Too many requests per minute.",
                }
            },
        )
        mock_response = MagicMock(text="ok")
        mock_client.models.generate_content.side_effect = [rate_err, mock_response]

        with patch("gemini_client.time.sleep") as mock_sleep:
            result = gemini_client.generate_content_with_retry(
                contents="hello",
                model_name="gemini-flash-latest",
                client=mock_client,
                max_attempts=3,
            )

        self.assertEqual(result.text, "ok")
        self.assertEqual(mock_client.models.generate_content.call_count, 2)
        mock_sleep.assert_called_once()

    def test_429_temporary_rate_limit_stops_after_one_retry(self):
        mock_client = MagicMock()
        rate_err = errors.ClientError(
            429,
            {
                "error": {
                    "code": 429,
                    "status": "RESOURCE_EXHAUSTED",
                    "message": "Too many requests per minute (RPM rate limit).",
                }
            },
        )
        mock_client.models.generate_content.side_effect = [rate_err, rate_err, rate_err]

        with (
            patch("gemini_client.time.sleep"),
            self.assertRaises(gemini_client.GeminiRateLimitError) as ctx,
        ):
            gemini_client.generate_content_with_retry(
                contents="hello",
                model_name="gemini-flash-latest",
                client=mock_client,
                max_attempts=3,
            )

        self.assertEqual(mock_client.models.generate_content.call_count, 2)
        self.assertEqual(ctx.exception.status_code, 429)

    def test_404_distinguishes_model_error_from_generic_not_found(self):
        model_404 = errors.ClientError(
            404,
            {
                "error": {
                    "code": 404,
                    "status": "NOT_FOUND",
                    "message": "models/gemini-bad is not found for API version v1beta",
                }
            },
        )
        classified_model = gemini_client.classify_gemini_error(
            model_404, model_name="gemini-bad"
        )
        self.assertIsInstance(classified_model, gemini_client.GeminiModelError)
        self.assertEqual(classified_model.status_code, 502)

        resource_404 = errors.ClientError(
            404,
            {
                "error": {
                    "code": 404,
                    "status": "NOT_FOUND",
                    "message": "CachedContent item_999 was not found.",
                }
            },
        )
        classified_resource = gemini_client.classify_gemini_error(
            resource_404, model_name="gemini-flash-latest"
        )
        self.assertNotIsInstance(classified_resource, gemini_client.GeminiModelError)
        self.assertIsInstance(classified_resource, gemini_client.GeminiServiceError)
        self.assertEqual(classified_resource.status_code, 502)

    def test_temporary_503_retries_bounded_and_recovers(self):
        mock_client = MagicMock()
        server_err = errors.ServerError(
            503,
            {
                "error": {
                    "code": 503,
                    "status": "UNAVAILABLE",
                    "message": "The model is overloaded. Please try again later.",
                }
            },
        )
        mock_response = MagicMock(text="recovered")
        mock_client.models.generate_content.side_effect = [
            server_err,
            server_err,
            mock_response,
        ]

        with patch("gemini_client.time.sleep") as mock_sleep:
            result = gemini_client.generate_content_with_retry(
                contents="hello",
                model_name="gemini-flash-latest",
                client=mock_client,
                max_attempts=3,
            )

        self.assertEqual(result.text, "recovered")
        self.assertEqual(mock_client.models.generate_content.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    def test_api_key_is_redacted_from_error_messages(self):
        fake_key = "AIzaSyTestSecretKeyValue1234567890ABCDEF"
        with patch.dict(os.environ, {"GEMINI_API_KEY": fake_key}):
            err = RuntimeError(f"Request failed with key={fake_key}")
            classified = gemini_client.classify_gemini_error(err)
            self.assertNotIn(fake_key, classified.user_message)
            self.assertIn("[REDACTED]", classified.user_message)

    def test_fastapi_endpoints_return_clear_http_errors_on_gemini_failures(self):
        client = TestClient(main.app)
        zip_bytes = _make_sample_zip_bytes()

        with patch(
            "main.answer_codebase_question",
            side_effect=gemini_client.GeminiQuotaError(
                "Gemini API quota exhausted. Wait for your free-tier quota to reset."
            ),
        ):
            resp = client.post(
                "/ask-codebase?question=Where+is+calculate_total",
                files={"file": ("repo.zip", zip_bytes, "application/zip")},
            )
        self.assertEqual(resp.status_code, 429)
        self.assertIn("quota", resp.json()["detail"].lower())

        with patch(
            "main.generate_ai_impact_report",
            side_effect=gemini_client.GeminiModelError(
                "Configured Gemini model 'bad-model' is unavailable or unsupported."
            ),
        ):
            resp = client.post(
                "/analyze-impact-ai?target_function=calculate_total",
                files={"file": ("repo.zip", zip_bytes, "application/zip")},
            )
        self.assertEqual(resp.status_code, 502)
        self.assertIn("unavailable", resp.json()["detail"].lower())

        with patch(
            "main.run_code_agent",
            side_effect=gemini_client.GeminiConfigError(
                "GEMINI_API_KEY is not configured. Add it to backend/.env to use AI features."
            ),
        ):
            resp = client.post(
                "/agent/analyze?request=Check+impact",
                files={"file": ("repo.zip", zip_bytes, "application/zip")},
            )
        self.assertEqual(resp.status_code, 503)
        self.assertIn("GEMINI_API_KEY", resp.json()["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
