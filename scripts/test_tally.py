import importlib.util
import io
import os
import pathlib
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch
from urllib.error import HTTPError


spec = importlib.util.spec_from_file_location("tally", pathlib.Path(__file__).with_name("tally.py"))
tally = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tally)


class TallyCompatibilityTests(unittest.TestCase):
    def test_api_version(self) -> None:
        self.assertEqual(tally.API_VERSION, "2026-08-04")

    def test_form_statuses(self) -> None:
        self.assertNotIn("DELETED", tally.FORM_STATUSES)

    def test_simplified_heading(self) -> None:
        for block_type in ("HEADING", "HEADING_3"):
            with self.subTest(block_type=block_type):
                blocks = tally._expand_simplified_block({"type": block_type, "label": "Heading"})
                self.assertEqual(len(blocks), 1)
                self.assertEqual(blocks[0]["type"], "HEADING_3")
                self.assertEqual(blocks[0]["groupType"], "HEADING_3")

    def test_load_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            dotenv_path = pathlib.Path(directory) / ".env"
            dotenv_path.write_text(
                "\n  # comment\nno equals\n=ignored\n"
                "TALLY_TEST_MISSING = 'from file'\n"
                'TALLY_TEST_QUOTED="double quoted"\n'
                "TALLY_TEST_EXISTING=from file\nTALLY_TEST_EQUALS=a=b\n",
                encoding="utf-8",
            )
            os.environ["TALLY_TEST_EXISTING"] = "from environment"
            tally._load_dotenv(dotenv_path)
            self.assertEqual(os.environ["TALLY_TEST_MISSING"], "from file")
            self.assertEqual(os.environ["TALLY_TEST_QUOTED"], "double quoted")
            self.assertEqual(os.environ["TALLY_TEST_EXISTING"], "from environment")
            self.assertEqual(os.environ["TALLY_TEST_EQUALS"], "a=b")
            self.assertNotIn("no equals", os.environ)

    def test_token_from_skill_root_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            root = pathlib.Path(directory)
            (root / ".env").write_text("TALLY_API_KEY=test-token\n", encoding="utf-8")
            with patch.object(tally, "__file__", str(root / "scripts" / "tally.py")):
                self.assertEqual(tally._token_from_env(), "test-token")

    def test_op_reference(self) -> None:
        for reference in (None, "op://Test/Tally/credential"):
            with self.subTest(reference=reference), patch.dict(os.environ, {}, clear=True):
                if reference is not None:
                    os.environ["TALLY_OP_REF"] = reference
                with patch.object(tally.subprocess, "run") as run:
                    run.return_value.returncode = 0
                    run.return_value.stdout = "test-token\n"
                    self.assertEqual(tally._token_from_op(), "test-token")
                    self.assertEqual(
                        run.call_args.args[0],
                        ["op", "read", reference or "op://Development/Tally API/credential"],
                    )

    def test_http_error_fixes(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                error = HTTPError(tally.API_BASE, status, "error", {}, io.BytesIO(b"{}"))
                with patch.object(tally, "_get_token", return_value=("test-token", "env")), \
                        patch.object(tally, "urlopen", side_effect=error):
                    with self.assertRaises(tally.CliError) as caught:
                        tally._request_with_retry("GET", "/users/me")
                self.assertEqual(caught.exception.http_status, status)
                if status == 401:
                    self.assertIn("Check TALLY_API_KEY", caught.exception.fix)
                    self.assertIn("creator leaves the organization it was created in", caught.exception.fix)
                    self.assertIn("create a new key in that organization", caught.exception.fix)
                else:
                    self.assertEqual(
                        caught.exception.fix,
                        "Check command arguments and verify access to the targeted form/workspace.",
                    )

    def test_update_rejects_deleted_status(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            tally.build_parser().parse_args(["form", "update", "--id", "x", "--status", "DELETED"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
