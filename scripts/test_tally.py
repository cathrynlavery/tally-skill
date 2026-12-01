import importlib.util
import io
import json
import os
import pathlib
import shlex
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import call, patch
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
                    self.assertEqual(
                        caught.exception.fix,
                        "Check that TALLY_API_KEY is valid and can access this resource. "
                        "A key also stops working when its creator leaves the organization "
                        "it was created in; create a new key in that organization.",
                    )
                else:
                    self.assertEqual(
                        caught.exception.fix,
                        "Check command arguments and verify access to the targeted form/workspace.",
                    )

    def test_update_rejects_deleted_status(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            tally.build_parser().parse_args(["form", "update", "--id", "x", "--status", "DELETED"])
        self.assertEqual(caught.exception.code, 2)


class TallyEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        network = patch.object(tally, "urlopen", side_effect=AssertionError("Network access forbidden"))
        network.start()
        self.addCleanup(network.stop)
        self.parser = tally.build_parser()

    def run_command(self, command, responses):
        args = self.parser.parse_args(shlex.split(command))
        output = io.StringIO()
        with patch.object(tally, "_request_with_retry", side_effect=[(r, None) for r in responses]) as request:
            with redirect_stdout(output), self.assertRaises(SystemExit) as caught:
                args.func(args, "tally " + command)
        self.assertEqual(caught.exception.code, 0)
        payload = json.loads(output.getvalue())
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["next_actions"])
        return payload, request

    def test_parser_new_commands(self) -> None:
        cases = {
            "folder list --workspace-id w": tally.cmd_folder_list,
            "folder create --workspace-id w --name Name --parent-id p": tally.cmd_folder_create,
            "folder update --workspace-id w --id f --name Name --to-workspace-id w2 --root": tally.cmd_folder_update,
            "folder update --workspace-id w --id f --parent-id p": tally.cmd_folder_update,
            "folder delete --workspace-id w --id f": tally.cmd_folder_delete,
            "workspace create --name Name": tally.cmd_workspace_create,
            "workspace update --id w --name Name": tally.cmd_workspace_update,
            "workspace delete --id w": tally.cmd_workspace_delete,
            "form create --blocks-file blocks.json --folder-id f --template-id t": tally.cmd_form_create,
            "form create-simple --name Name --fields Email=email --folder-id f": tally.cmd_form_create_simple,
            "form save-draft --id f --blocks-file blocks.json": tally.cmd_form_save_draft,
            "webhook list --form-id f": tally.cmd_webhook_list,
            "webhook update --id h --url https://example.com --disable --signing-secret-env SECRET": tally.cmd_webhook_update,
            "org users": tally.cmd_org_users,
            "org invites --org-id o": tally.cmd_org_invites,
            "org remove-user --user-id u": tally.cmd_org_remove_user,
            "org invite --email a@example.com --email b@example.com --workspace-id w --workspace-id w2": tally.cmd_org_invite,
            "org cancel-invite --id i": tally.cmd_org_cancel_invite,
        }
        for kind in ("metrics", "visits", "submissions", "dimensions", "drop-off"):
            cases[f"analytics {kind} --form-id f"] = tally.cmd_analytics
        for command, handler in cases.items():
            with self.subTest(command=command):
                args = self.parser.parse_args(shlex.split(command))
                self.assertIs(args.func, handler)

    def test_parser_mutually_exclusive_flags(self) -> None:
        for command in (
            "folder update --workspace-id w --id f --parent-id p --root",
            "webhook update --id h --enable --disable",
        ):
            with self.subTest(command=command), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                self.parser.parse_args(shlex.split(command))
            self.assertEqual(caught.exception.code, 2)

    def test_duplicate_uuids(self) -> None:
        tally._validate_block_uuids([])
        tally._validate_block_uuids([{"uuid": "one"}, {"uuid": "two"}])
        with self.assertRaisesRegex(tally.CliError, "Duplicate block uuid: repeated"):
            tally._validate_block_uuids([{"uuid": "repeated"}, {"uuid": "repeated"}])

    def test_duplicate_uuids_rejected_before_form_requests(self) -> None:
        blocks = [{"uuid": "repeated", "type": "TEXT"}] * 2
        with tempfile.TemporaryDirectory() as directory:
            blocks_file = pathlib.Path(directory) / "blocks.json"
            blocks_file.write_text(json.dumps(blocks), encoding="utf-8")
            for command in (
                f"form create --blocks-file {shlex.quote(str(blocks_file))}",
                f"form update --id f --blocks-file {shlex.quote(str(blocks_file))}",
                f"form save-draft --id f --blocks-file {shlex.quote(str(blocks_file))}",
                "form create-simple --name Name --fields Email=email",
            ):
                with self.subTest(command=command), patch.object(tally, "_request_with_retry") as request, \
                        patch.object(tally, "_build_simple_form_blocks", return_value=blocks):
                    args = self.parser.parse_args(shlex.split(command))
                    with self.assertRaisesRegex(tally.CliError, "repeated"):
                        args.func(args, command)
                    request.assert_not_called()

    def test_webhook_redaction(self) -> None:
        webhook = {"signingSecret": "secret", "httpHeaders": [
            {"name": "Authorization", "value": "credential"}, {"name": "Empty", "value": None},
        ]}
        redacted = tally._redact_signing_secret({"webhooks": [webhook]})["webhooks"][0]
        self.assertEqual(redacted["signingSecret"], "[redacted]")
        self.assertEqual(redacted["httpHeaders"], [
            {"name": "Authorization", "value": "[redacted]"}, {"name": "Empty", "value": "[redacted]"},
        ])
        self.assertEqual(webhook["httpHeaders"][0]["value"], "credential")
        self.assertEqual(webhook["signingSecret"], "secret")

    def test_analytics_periods_and_null_response(self) -> None:
        for period in tally.ANALYTICS_PERIODS:
            with self.subTest(period=period):
                payload, request = self.run_command(f"analytics drop-off --form-id f --period {period}", [None])
                request.assert_called_once_with("GET", "/forms/f/analytics/drop-off", params={"period": period})
                self.assertEqual(payload["result"], {"formId": "f", "period": period, "kind": "drop-off", "data": None})
        payload, request = self.run_command("analytics metrics --form-id f", [{"visits": 1}])
        self.assertEqual(payload["result"]["period"], "30d")
        self.assertEqual(payload["result"]["data"], {"visits": 1})
        request.assert_called_once_with("GET", "/forms/f/analytics/metrics", params={"period": "30d"})
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.parser.parse_args(["analytics", "metrics", "--form-id", "f", "--period", "invalid"])

    def test_folder_and_workspace_requests(self) -> None:
        cases = [
            ("folder list --workspace-id w", call("GET", "/workspaces/w/folders"), [{"id": "f"}], "folders"),
            ("folder create --workspace-id w --name Name", call("POST", "/workspaces/w/folders", body={"name": "Name"}), {"id": "f"}, "folder"),
            ("folder create --workspace-id w --name Name --parent-id p", call("POST", "/workspaces/w/folders", body={"name": "Name", "parentId": "p"}), {"id": "f"}, "folder"),
            ("folder update --workspace-id w --id f --root", call("PATCH", "/workspaces/w/folders/f", body={"parentId": None}), {"id": "f"}, "folder"),
            ("folder update --workspace-id w --id f --name New --to-workspace-id w2 --parent-id p", call("PATCH", "/workspaces/w/folders/f", body={"name": "New", "workspaceId": "w2", "parentId": "p"}), {"id": "f"}, "folder"),
            ("folder delete --workspace-id w --id f", call("DELETE", "/workspaces/w/folders/f"), {}, "deleted"),
            ("workspace create --name Name", call("POST", "/workspaces", body={"name": "Name"}), {"id": "w"}, "workspace"),
            ("workspace update --id w --name New", call("PATCH", "/workspaces/w", body={"name": "New"}), {"id": "w"}, "workspace"),
            ("workspace delete --id w", call("DELETE", "/workspaces/w"), {}, "deleted"),
        ]
        for command, expected, response, key in cases:
            with self.subTest(command=command):
                payload, request = self.run_command(command, [response])
                self.assertEqual(request.call_args_list, [expected])
                self.assertEqual(payload["result"][key], True if key == "deleted" else response)

    def test_updates_require_change_flags(self) -> None:
        for command in ("folder update --workspace-id w --id f", "webhook update --id h"):
            with self.subTest(command=command), patch.object(tally, "_request_with_retry") as request:
                args = self.parser.parse_args(shlex.split(command))
                with self.assertRaisesRegex(tally.CliError, "No update fields provided"):
                    args.func(args, command)
                request.assert_not_called()

    def test_form_create_metadata_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            blocks_file = pathlib.Path(directory) / "blocks.json"
            meta = {"blocks": [], "folderId": "old-f", "templateId": "old-t", "workspaceId": "old-w", "status": "DRAFT"}
            blocks_file.write_text(json.dumps(meta), encoding="utf-8")
            command = f"form create --blocks-file {shlex.quote(str(blocks_file))}"
            _, request = self.run_command(command, [{"id": "f"}])
            request.assert_called_once_with("POST", "/forms", body=meta)
            _, request = self.run_command(command + " --folder-id new-f --template-id new-t --workspace-id new-w --status PUBLISHED", [{"id": "f"}])
            request.assert_called_once_with("POST", "/forms", body={**meta, "folderId": "new-f", "templateId": "new-t", "workspaceId": "new-w", "status": "PUBLISHED"})
        _, request = self.run_command("form create-simple --name Name --fields Email=email --folder-id folder", [{"id": "f"}])
        self.assertEqual(request.call_args.kwargs["body"]["folderId"], "folder")

    def test_save_draft_loads_simplified_blocks_and_only_settings(self) -> None:
        for settings in ({}, {"settings": {"isClosed": True}}):
            with self.subTest(settings=settings), tempfile.TemporaryDirectory() as directory:
                blocks_file = pathlib.Path(directory) / "blocks.json"
                blocks_file.write_text(json.dumps({"blocks": [{"type": "email", "label": "Email"}], "status": "PUBLISHED", **settings}), encoding="utf-8")
                payload, request = self.run_command(f"form save-draft --id f --blocks-file {shlex.quote(str(blocks_file))}", [{"id": "f", "hasDraftBlocks": True}])
                body = request.call_args.kwargs["body"]
                self.assertEqual(request.call_args.args, ("PATCH", "/forms/f/blocks"))
                self.assertEqual(set(body), {"blocks"} | set(settings))
                self.assertEqual([b["type"] for b in body["blocks"]], ["TITLE", "INPUT_EMAIL"])
                if settings:
                    self.assertEqual(body["settings"], settings["settings"])
                self.assertIn({"command": "tally form update --id f --status PUBLISHED", "description": "Publish the saved draft blocks"}, payload["next_actions"])

    def test_webhook_list_filter_and_output_redaction(self) -> None:
        webhook = {"id": "h", "signingSecret": "secret", "httpHeaders": [{"name": "Authorization", "value": "credential"}]}
        for command, response in (
            ("webhook create --form-id f --url https://example.com", webhook),
            ("webhook events --id h", {"events": [{"id": "e", "webhook": webhook}]}),
            ("webhook list --form-id f --limit 2", {"webhooks": [webhook], "hasMore": True, "page": 1}),
        ):
            with self.subTest(command=command):
                payload, request = self.run_command(command, [response])
                self.assertNotIn('"secret"', json.dumps(payload))
                self.assertNotIn('"credential"', json.dumps(payload))
                if command.startswith("webhook list"):
                    request.assert_called_once_with("GET", "/webhooks", params={"formId": "f", "limit": 2})
                    self.assertIn("tally webhook list --page 2 --limit 2 --form-id f", [a["command"] for a in payload["next_actions"]])
        _, request = self.run_command("webhook list --form-id f --all", [{"webhooks": [], "hasMore": True}, {"webhooks": [webhook], "hasMore": False}])
        self.assertEqual(request.call_args_list, [call("GET", "/webhooks", params={"formId": "f", "page": page}) for page in (1, 2)])

    def test_webhook_update_pages_and_preserves_required_values(self) -> None:
        current = {"id": "h", "url": "https://example.com", "eventTypes": ["FORM_RESPONSE"], "isEnabled": True, "httpHeaders": [{"name": "Authorization", "value": "credential"}], "signingSecret": "old"}
        for flags, changes in (
            ("--disable", {"isEnabled": False}),
            ("--enable", {"isEnabled": True}),
            ("--url https://new.example.com", {"url": "https://new.example.com"}),
            ("--signing-secret-env TALLY_TEST_SECRET", {"signingSecret": "new"}),
        ):
            with self.subTest(flags=flags), patch.dict(os.environ, {"TALLY_TEST_SECRET": "new"}):
                payload, request = self.run_command("webhook update --id h " + flags, [{"webhooks": [{"id": "other"}], "hasMore": True}, {"webhooks": [current], "hasMore": False}, current])
                body = {key: current[key] for key in ("url", "eventTypes", "isEnabled", "signingSecret", "httpHeaders")}
                body.update(changes)
                self.assertEqual(request.call_args_list, [
                    call("GET", "/webhooks", params={"page": 1}),
                    call("GET", "/webhooks", params={"page": 2}),
                    call("PATCH", "/webhooks/h", body=body),
                ])
                self.assertEqual(payload["result"]["webhook"]["signingSecret"], "[redacted]")
                self.assertEqual(payload["result"]["webhook"]["httpHeaders"][0]["value"], "[redacted]")

    def test_webhook_update_preserves_credentials_and_redacts_output(self) -> None:
        current = {
            "id": "h", "url": "https://example.com", "eventTypes": ["FORM_RESPONSE"],
            "isEnabled": True, "signingSecret": "existing-secret",
            "httpHeaders": [{"name": "Authorization", "value": "existing-credential"}],
        }
        for flags, expected_secret in (
            ("--disable", "existing-secret"),
            ("--disable --signing-secret-env TALLY_TEST_SECRET", "replacement-secret"),
        ):
            with self.subTest(flags=flags), patch.dict(os.environ, {"TALLY_TEST_SECRET": "replacement-secret"}), \
                    patch.object(tally, "_paginate_by_page", return_value={"webhooks": [current]}) as paginate:
                updated = {**current, "isEnabled": False, "signingSecret": expected_secret}
                payload, request = self.run_command("webhook update --id h " + flags, [updated])
                paginate.assert_called_once_with(method="GET", path="/webhooks", params={}, items_key="webhooks")
                request.assert_called_once_with(
                    "PATCH", "/webhooks/h", body={key: value for key, value in updated.items() if key != "id"},
                )
                webhook = payload["result"]["webhook"]
                self.assertEqual(webhook["signingSecret"], "[redacted]")
                self.assertEqual(webhook["httpHeaders"], [{"name": "Authorization", "value": "[redacted]"}])
                for value in ("existing-secret", "replacement-secret", "existing-credential"):
                    self.assertNotIn(value, json.dumps(payload))
                self.assertEqual(current["signingSecret"], "existing-secret")
                self.assertEqual(current["httpHeaders"][0]["value"], "existing-credential")

    def test_webhook_update_not_found(self) -> None:
        args = self.parser.parse_args(["webhook", "update", "--id", "missing", "--disable"])
        with patch.object(tally, "_request_with_retry", return_value=({"webhooks": [], "hasMore": False}, None)) as request:
            with self.assertRaisesRegex(tally.CliError, "Webhook not found"):
                args.func(args, "tally webhook update")
            request.assert_called_once_with("GET", "/webhooks", params={"page": 1})

    def test_organization_requests_with_lookup_and_override(self) -> None:
        cases = [
            ("org users", call("GET", "/organizations/o/users"), [{"id": "u"}], {"users": [{"id": "u"}]}),
            ("org invites", call("GET", "/organizations/o/invites"), [{"id": "i"}], {"invites": [{"id": "i"}]}),
            ("org remove-user --user-id u", call("DELETE", "/organizations/o/users/u"), {}, {"removed": True, "userId": "u"}),
            ("org invite --email a@example.com --email b@example.com --workspace-id w --workspace-id w2", call("POST", "/organizations/o/invites", body={"emails": ["a@example.com", "b@example.com"], "workspaceIds": ["w", "w2"]}), [{"id": "i"}], {"invites": [{"id": "i"}]}),
            ("org cancel-invite --id i", call("DELETE", "/organizations/o/invites/i"), {}, {"cancelled": True, "inviteId": "i"}),
        ]
        for command, expected, response, result in cases:
            for override in (False, True):
                with self.subTest(command=command, override=override):
                    responses = [response] if override else [{"organizationId": "o"}, response]
                    payload, request = self.run_command(command + (" --org-id o" if override else ""), responses)
                    self.assertEqual(request.call_args_list, ([] if override else [call("GET", "/users/me")]) + [expected])
                    self.assertEqual(payload["result"], {"organizationId": "o", **result})


if __name__ == "__main__":
    unittest.main()
