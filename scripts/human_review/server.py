"""Loopback-only review UI and strict JSON API; never execute packet code."""

from __future__ import annotations

import argparse
import hmac
import json
import secrets
import sys
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .storage import ConflictError, ReviewStore, StorageError, unique_object, utc_now

MAX_BODY = 128 * 1024
FORM_DEFAULTS: dict[str, Any] = {
    "step": 0,
    "verdicts": {},
    "rationale": "",
    "inspected_materials": [],
    "inspected_cases": [],
    "opened_materials": [],
    "ai_reasoning_opened": False,
    "prior_exposure": "",
    "assistance": "",
    "affirmed": False,
}
FORM_REQUIRED = {"reviewer", "packet_id", "packet_hash"}
STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


class RequestError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _reject_constant(_value: str) -> None:
    raise ValueError("Non-finite JSON value")


def validate_form(data: Any, server: ReviewServer, submit: bool) -> dict[str, Any]:
    allowed = FORM_REQUIRED | set(FORM_DEFAULTS) | ({"submission_id"} if submit else set())
    required = allowed if submit else FORM_REQUIRED
    if not isinstance(data, dict) or set(data) - allowed or required - set(data):
        raise RequestError("Form has missing or unknown fields")
    form = {**FORM_DEFAULTS, **data}
    reviewer, packet_id = form["reviewer"], form["packet_id"]
    if not isinstance(reviewer, str) or reviewer not in server.reviewer_ids:
        raise RequestError("Unknown reviewer")
    if not isinstance(packet_id, str) or packet_id not in server.catalog.packets:
        raise RequestError("Unknown packet")
    packet = server.catalog.packets[packet_id]
    if form["packet_hash"] != packet["packet_hash"]:
        raise RequestError("Packet changed; reload it before saving this review", 409)
    if type(form["step"]) is not int or not 0 <= form["step"] <= 4:
        raise RequestError("Step must be an integer from 0 to 4")
    for key in ("ai_reasoning_opened", "affirmed"):
        if type(form[key]) is not bool:
            raise RequestError(f"{key} must be a boolean")
    for key, limit in (("rationale", 16000), ("prior_exposure", 4000), ("assistance", 4000)):
        value = form[key]
        if (
            not isinstance(value, str)
            or len(value) > limit
            or any(ord(char) < 32 and char not in "\n\r\t" for char in value)
            or any(0xD800 <= ord(char) <= 0xDFFF for char in value)
        ):
            raise RequestError(
                f"{key} must be text of at most {limit} characters, without control characters"
            )
        if submit and not value.strip():
            raise RequestError(f"{key} is required for a submission")
    materials = {item["id"] for item in packet["materials"]}
    cases = {item["id"] for item in packet["cases"]}
    for key, known in (
        ("inspected_materials", materials),
        ("opened_materials", materials),
        ("inspected_cases", cases),
    ):
        value = form[key]
        if (
            not isinstance(value, list)
            or len(value) > len(known)
            or any(not isinstance(item, str) or item not in known for item in value)
            or len(set(value)) != len(value)
        ):
            raise RequestError(f"{key} must contain distinct known identifiers")
        form[key] = sorted(value)
    verdict_keys = {"oracle"} if packet["kind"] == "oracle" else {"specification", "domain", "reference"}
    verdicts = form["verdicts"]
    choices = {"approve", "reject", "unresolved"} if submit else {"", "approve", "reject", "unresolved"}
    if (
        not isinstance(verdicts, dict)
        or set(verdicts) - verdict_keys
        or (submit and set(verdicts) != verdict_keys)
        or any(not isinstance(value, str) or value not in choices for value in verdicts.values())
    ):
        raise RequestError("Select a valid verdict for each relevant review dimension")
    if submit:
        if not form["affirmed"]:
            raise RequestError("Explicit personal review affirmation is required")
        try:
            if not isinstance(form["submission_id"], str):
                raise ValueError
            form["submission_id"] = str(uuid.UUID(form["submission_id"]))
        except (ValueError, AttributeError) as exc:
            raise RequestError("submission_id must be a UUID") from exc
        if "approve" in verdicts.values():
            needed = {"proposal", "upstream", "prepared"}
            if packet_id == "429":
                needed.add("oracle")
            if not needed.issubset(form["inspected_materials"]) or not form["inspected_cases"]:
                raise RequestError(
                    "Approval requires declared inspection of required materials and at least one case"
                )
    return form


class ReviewServer(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True
    allow_reuse_address = True

    def __init__(
        self,
        catalog: Any,
        data_dir: Path,
        port: int,
        source_commit: str,
        reviewers: list[dict[str, str]],
    ) -> None:
        self.catalog = catalog
        self.source_commit = source_commit
        self.reviewers = reviewers
        self.reviewer_ids = [item["id"] for item in reviewers]
        self.token = secrets.token_urlsafe(32)
        self.store = ReviewStore(data_dir)
        try:
            super().__init__(("127.0.0.1", port), ReviewHandler)
        except BaseException:
            self.store.close()
            raise
        self.allowed_hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        self.allowed_origins = {f"http://{host}" for host in self.allowed_hosts}

    def server_close(self) -> None:
        try:
            super().server_close()
        finally:
            self.store.close()


class ReviewHandler(BaseHTTPRequestHandler):
    server: ReviewServer
    server_version = "LocalReview/1"
    sys_version = ""

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, _format: str, *_args: Any) -> None:
        # Form content, reviewer choices, and URL query values stay out of logs.
        pass

    def _reply(
        self, status: int, body: bytes, mime: str = "application/json", download: str | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
            "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )
        self.send_header("Connection", "close")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def _json(self, status: int, value: Any, download: str | None = None) -> None:
        self._reply(
            status, json.dumps(value, ensure_ascii=False, allow_nan=False).encode(), download=download
        )

    def _boundary(self, mutation: bool = False) -> None:
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0] not in self.server.allowed_hosts:
            raise RequestError("Invalid Host header", 403)
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise RequestError("Cross-site requests are not allowed", 403)
        origins = self.headers.get_all("Origin", [])
        if origins and (len(origins) != 1 or origins[0] not in self.server.allowed_origins):
            raise RequestError("Cross-origin requests are not allowed", 403)
        if mutation:
            tokens = self.headers.get_all("X-Review-Token", [])
            if (
                len(tokens) != 1
                or not tokens[0].isascii()
                or not hmac.compare_digest(tokens[0], self.server.token)
            ):
                raise RequestError("Missing or invalid review token", 403)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._json(code, {"error": "Unsupported method or malformed HTTP request"})

    def _route(self) -> tuple[str, dict[str, list[str]]]:
        try:
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=4)
        except ValueError as exc:
            raise RequestError("Invalid request URL") from exc
        if parsed.scheme or parsed.netloc or parsed.fragment or "%" in parsed.path:
            raise RequestError("Invalid request path", 404)
        return parsed.path, query

    def _reviewer(self, query: dict[str, list[str]]) -> str:
        if set(query) != {"reviewer"} or len(query["reviewer"]) != 1:
            raise RequestError("Exactly one reviewer parameter is required")
        reviewer = query["reviewer"][0]
        if reviewer not in self.server.reviewer_ids:
            raise RequestError("Unknown reviewer")
        return reviewer

    def do_GET(self) -> None:
        try:
            self._boundary()
            path, query = self._route()
            if path in {"/api/state", "/api/export"}:
                reviewer = self._reviewer(query)
                state = self.server.store.view(
                    reviewer, self.server.reviewer_ids, list(self.server.catalog.packets)
                )
                if path == "/api/state":
                    self._json(200, state)
                else:
                    self._json(
                        200,
                        {
                            "schema_version": 1,
                            "exported_at": utc_now(),
                            "reviewer": reviewer,
                            "identity_basis": "self-declared-local-reviewer",
                            "status": "human-entered-pending-lead-verification",
                            "source_commit": self.server.source_commit,
                            "records": state["records"],
                        },
                        download=f"human-reviews-{reviewer}.json",
                    )
                return
            if query:
                raise RequestError("Unexpected query parameters")
            if path == "/api/bootstrap":
                fields = ("id", "title", "kind", "assignments", "assignment_basis", "case_count", "summary")
                self._json(
                    200,
                    {
                        "token": self.server.token,
                        "source_commit": self.server.source_commit,
                        "reviewers": self.server.reviewers,
                        "packets": [
                            {key: packet[key] for key in fields}
                            for packet in self.server.catalog.packets.values()
                        ],
                        "default_reviewer": "florinbrunner",
                    },
                )
            elif path.startswith("/api/packets/"):
                packet_id = path.removeprefix("/api/packets/")
                if packet_id not in self.server.catalog.packets:
                    raise RequestError("Unknown packet", 404)
                self._json(200, self.server.catalog.packets[packet_id])
            elif path.startswith("/api/materials/"):
                parts = path.split("/")
                if len(parts) != 5 or (parts[3], parts[4]) not in self.server.catalog.materials:
                    raise RequestError("Unknown material", 404)
                self._reply(200, self.server.catalog.materials[parts[3], parts[4]], "text/plain")
            elif path in STATIC:
                filename, mime = STATIC[path]
                self._reply(200, (Path(__file__).parent / "static" / filename).read_bytes(), mime)
            else:
                raise RequestError("Not found", 404)
        except RequestError as exc:
            self._json(exc.status, {"error": str(exc)})
        except (OSError, StorageError, ValueError):
            self._json(500, {"error": "Local read failed; no review was changed"})

    def do_POST(self) -> None:
        try:
            self._boundary(mutation=True)
            path, query = self._route()
            if query or path not in {"/api/draft", "/api/submit"}:
                raise RequestError("Not found", 404)
            if self.headers.get_all("Transfer-Encoding"):
                raise RequestError("Transfer encoding is not accepted")
            types = self.headers.get_all("Content-Type", [])
            if len(types) != 1 or types[0].split(";", 1)[0].strip().lower() != "application/json":
                raise RequestError("Content-Type must be application/json", 415)
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                raise RequestError("A single valid Content-Length is required", 411)
            if len(lengths[0]) > 8:
                raise RequestError("Request body exceeds the permitted size", 413)
            length = int(lengths[0])
            if not 0 < length <= MAX_BODY:
                raise RequestError("Request body exceeds the permitted size", 413)
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise RequestError("Incomplete request body")
            try:
                data = json.loads(
                    raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=_reject_constant
                )
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise RequestError("Body must be valid JSON with unique object keys") from exc
            submit = path == "/api/submit"
            form = validate_form(data, self.server, submit)
            if submit:
                packet = self.server.catalog.packets[form["packet_id"]]
                record, duplicate = self.server.store.submit(
                    form,
                    {
                        "source_commit": self.server.source_commit,
                        "materials_manifest": packet["materials"],
                        "identity_basis": "self-declared-local-reviewer",
                        "inspection_basis": "reviewer declarations; opening a material does not establish review",
                    },
                )
                self._json(200, {"record": record, "duplicate": duplicate})
            else:
                self._json(200, {"saved_at": self.server.store.save_draft(form)})
        except RequestError as exc:
            self._json(exc.status, {"error": str(exc)})
        except ConflictError as exc:
            self._json(409, {"error": str(exc)})
        except (OSError, StorageError, ValueError):
            self._json(
                500,
                {"error": "Local save failed; submission was not confirmed. Preserve your input and retry."},
            )

    def do_OPTIONS(self) -> None:
        self._json(405, {"error": "Method not allowed"})


def create_server(
    catalog: Any,
    data_dir: Path,
    port: int = 8765,
    *,
    source_commit: str | None = None,
    reviewers: list[dict[str, str]] | None = None,
) -> ReviewServer:
    from .packets import REVIEWERS

    return ReviewServer(
        catalog, data_dir, port, source_commit or catalog.source_commit, reviewers or REVIEWERS
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Open the local human review interface (self-declared reviewer identity)"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--open", action="store_true", help="Open the local URL in your browser")
    args = parser.parse_args(argv)
    repo = Path(__file__).resolve().parents[2]
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    from .packets import Catalog

    try:
        catalog = Catalog(repo)
        server = create_server(catalog, args.data_dir or repo / ".agent-state" / "human-reviews", args.port)
    except (OSError, StorageError, ValueError) as exc:
        print(f"Review server could not start: {exc}", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Local human review: {url}", flush=True)
    print(f"Private records: {server.store.directory}", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
