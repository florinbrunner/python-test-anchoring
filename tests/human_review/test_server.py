from __future__ import annotations

import copy
import hashlib
import http.client
import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.human_review.server import MAX_BODY, ReviewServer


class FixtureCatalog:
    def __init__(self):
        content = b"# source text only\nraise RuntimeError('must never execute')\n"
        self.materials = {("429", key): content for key in ("proposal", "upstream", "prepared", "oracle")}
        self.packets = {
            "429": {
                "id": "429",
                "title": "Fixture oracle",
                "kind": "oracle",
                "assignments": ["florinbrunner"],
                "assignment_basis": "fixture",
                "case_count": 1,
                "summary": "Fixture only",
                "packet_hash": "fixture-packet-hash",
                "materials": [
                    {
                        "id": key,
                        "label": key,
                        "path": f"data/{key}.txt",
                        "sha256": hashlib.sha256(content).hexdigest(),
                        "size": len(content),
                    }
                    for _, key in self.materials
                ],
                "cases": [{"id": "case-1"}],
            }
        }


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = ReviewServer(
            FixtureCatalog(),
            Path(self.temp.name).resolve() / "state",
            0,
            "fixed-source-commit",
            [{"id": "florinbrunner", "name": "Florin"}, {"id": "other", "name": "Other"}],
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.form = {
            "reviewer": "florinbrunner",
            "packet_id": "429",
            "packet_hash": "fixture-packet-hash",
            "step": 4,
            "verdicts": {"oracle": "approve"},
            "rationale": "I manually checked the arithmetic on this case.",
            "inspected_materials": ["proposal", "upstream", "prepared", "oracle"],
            "inspected_cases": ["case-1"],
            "opened_materials": ["proposal", "upstream", "prepared", "oracle"],
            "ai_reasoning_opened": False,
            "prior_exposure": "None declared.",
            "assistance": "No assistance declared.",
            "affirmed": True,
            "submission_id": str(uuid.uuid4()),
        }

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None, raw=False):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        values = {"X-Review-Token": self.server.token, "Content-Type": "application/json"}
        if headers:
            values.update(headers)
        payload = body if raw else json.dumps(body) if body is not None else None
        connection.request(method, path, body=payload, headers=values)
        response = connection.getresponse()
        data = response.read()
        result = (response.status, dict(response.getheaders()), data)
        connection.close()
        return result

    def test_bootstrap_and_exact_material_source_without_execution(self):
        status, headers, body = self.request("GET", "/api/bootstrap")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["token"], self.server.token)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("unsafe-inline", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        status, headers, body = self.request("GET", "/api/materials/429/prepared")
        self.assertEqual(status, 200)
        self.assertEqual(body, self.server.catalog.materials["429", "prepared"])
        self.assertTrue(headers["Content-Type"].startswith("text/plain"))

    def test_submit_idempotency_revision_and_private_export(self):
        first_status, _, body = self.request("POST", "/api/submit", self.form)
        first = json.loads(body)
        self.assertEqual(first_status, 200, first)
        self.assertFalse(first["duplicate"])
        self.assertEqual(first["record"]["status"], "human-entered-pending-lead-verification")
        status, _, body = self.request("POST", "/api/submit", self.form)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"record": first["record"], "duplicate": True})
        changed = {**self.form, "rationale": "A revised finding."}
        self.assertEqual(self.request("POST", "/api/submit", changed)[0], 409)
        changed["submission_id"] = str(uuid.uuid4())
        self.assertEqual(self.request("POST", "/api/submit", changed)[0], 200)
        other = {
            **self.form,
            "reviewer": "other",
            "submission_id": str(uuid.uuid4()),
            "rationale": "Private other rationale",
        }
        self.assertEqual(self.request("POST", "/api/submit", other)[0], 200)
        _, _, body = self.request("GET", "/api/state?reviewer=florinbrunner")
        state = json.loads(body)
        self.assertEqual(len(state["records"]), 2)
        self.assertEqual(state["counts"]["other"]["429"], 1)
        self.assertNotIn(b"Private other rationale", body)
        status, headers, body = self.request("GET", "/api/export?reviewer=florinbrunner")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertEqual(json.loads(body)["records"][0]["source_commit"], "fixed-source-commit")
        self.assertNotIn(b"Private other rationale", body)

    def test_drafts_allow_incomplete_but_require_current_packet(self):
        draft = {key: self.form[key] for key in ("reviewer", "packet_id", "packet_hash")}
        self.assertEqual(self.request("POST", "/api/draft", draft)[0], 200)
        draft["packet_hash"] = "stale"
        self.assertEqual(self.request("POST", "/api/draft", draft)[0], 409)
        self.assertEqual(self.request("POST", "/api/submit", draft)[0], 400)

    def test_required_human_declarations_and_approval_materials(self):
        change: dict[str, Any]
        for change in (
            {"rationale": " "},
            {"affirmed": False},
            {"assistance": ""},
            {"prior_exposure": ""},
            {"verdicts": {}},
            {"inspected_cases": []},
            {"inspected_materials": ["proposal", "upstream", "prepared"]},
            {"step": True},
            {"inspected_cases": ["unknown"]},
            {"extra": "field"},
            {"submission_id": "not-a-uuid"},
        ):
            with self.subTest(change=change):
                self.assertEqual(self.request("POST", "/api/submit", {**self.form, **change})[0], 400)
        unresolved = {
            **self.form,
            "verdicts": {"oracle": "unresolved"},
            "inspected_cases": [],
            "inspected_materials": [],
        }
        self.assertEqual(self.request("POST", "/api/submit", unresolved)[0], 200)

    def test_host_origin_token_path_and_body_boundaries(self):
        for headers in (
            {"Host": "attacker.example"},
            {"Origin": "https://attacker.example"},
            {"Origin": "null"},
            {"X-Review-Token": "wrong"},
            {"X-Review-Token": ""},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.request("POST", "/api/submit", self.form, headers)[0], 403)
        self.assertEqual(self.request("GET", "/api/bootstrap", headers={"Host": "attacker.example"})[0], 403)
        for path in (
            "/api/materials/429/../../AGENTS.md",
            "/api/materials/429/%2e%2e",
            "/AGENTS.md",
            "/api/packets/nope",
        ):
            self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("GET", "/api/state?reviewer=other&reviewer=florinbrunner")[0], 400)
        self.assertEqual(
            self.request("POST", "/api/draft", self.form, {"Content-Type": "text/plain"})[0], 415
        )
        self.assertEqual(self.request("POST", "/api/draft", "x" * (MAX_BODY + 1), raw=True)[0], 413)
        self.assertEqual(
            self.request("POST", "/api/draft", '{"reviewer":"a","reviewer":"b"}', raw=True)[0], 400
        )

    def test_failed_save_returns_error_and_no_record(self):
        with patch.object(self.server.store, "_persist", side_effect=OSError("full disk")):
            status, _, body = self.request("POST", "/api/submit", copy.deepcopy(self.form))
        self.assertEqual(status, 500)
        self.assertIn("error", json.loads(body))
        self.assertEqual(self.server.store.view("florinbrunner", ["florinbrunner"], ["429"])["records"], [])


if __name__ == "__main__":
    unittest.main()
