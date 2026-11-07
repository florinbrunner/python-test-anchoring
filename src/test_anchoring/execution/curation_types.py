"""Exact reviewed curation requests; no model grammar or run authorization.

Pairs were recomputed from unchanged T032 PR #103 bytes at
commit ae125f442c780bf46dbb0e5f789cab655dfdbfa5, independently reviewed in
https://github.com/florinbrunner/python-test-anchoring/pull/103#issuecomment-6714409632.
The inert test archive preserves those bytes. Changing either side requires review
and a new image source snapshot; registry enrollment alone grants no admission.
"""

from __future__ import annotations

import ast

from .permitted import GRAMMAR_VERSION, SuiteAdmission, _admit_suite, _Grammar, _require, admit_suite
from .preparation import ExecutionRequest, prepare

CURATION_GRAMMAR_VERSION = "restricted-curation-int-v1"
CURATION_TYPE_REPORT_KIND = "restricted_pytest_curation_int_v1"

# Finite reviewed (implementation, public function, suite digests). No file discovery.
AUTHORIZATIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "4705bfce24cea5cfd0c76d4fae469ddd85f574228d608c73691adb0e245cfacd",
        "difference",
        (
            "4e4b874d0f2678974c7a8e5341c8467ab39527b39350b3b9326b280745dfc197",
            "0e4e47aeb1c06a2cf4b8a1a3bd412f6631cf0d196960c517da2c8681dacb6d58",
            "0aefdc675c55002a20dae921a77a4ab8c08b8e8ed208b1e2ace7849a0c21aae6",
            "4fd56f549d39824d8313d509a4a3d62d790edf384b5fdc3f68ea393a4fcc366e",
            "86500d5cf675a1334154db4b1d480e121db8151f95153b12a27358c78a8499a3",
            "dc033248619baf669a4a345dd9e7922037d2d76d3d647b96b02c3ea0695fbdc3",
            "a4d280488322e3940a58ee966e94a8c6b8ed404e4fb375ea5a56454a22bbd746",
            "aa8858329e01fe3b5c8700e7b63ab56c1da032418c6dd36c38141b3afe48f995",
            "cceb83205da06e2e37babbc316f72e3bd56147d8962a6475ad811849669468ae",
            "a357415b8ce7052863d6ddc77540d583b167013773539fcf406477247c100325",
            "96604b039daa2019a50fe06dd5728ae89cd413f4292ac99abd95033f7242a810",
            "e7f2427062a60edb87f3ed279a052c3f1eb75c9234d50aab1b86faea927170ec",
        ),
    ),
    (
        "bf348c640fbbef54d97623b98c00ffe866ddfc742f28b1c364953ec35dda8584",
        "next_smallest_palindrome",
        (
            "57fc422176cbeab6b82dad69dae2db87a8300ee9e5fe1bf7f8e44180c370fd7a",
            "2f620039b314128949f3476700f8ce6287f7437cc920ba788a286d33ef3bfa58",
            "04ef48ef6ab955790096f930de07eba4e0bd5f2534e1fdd6f802c498fa367709",
            "df844cbb512089c7add8ab1806d80dbfe832b097dfbdf08c234cd2225ff78e83",
            "fc8675316dcb06a63476665c891c59f77ec4c289b6492278367bb75e8dcd8549",
            "65030e2cb0eb169e11bda12d8cee03ceb5a7d545e7384045e34577da529ba28f",
            "a3f9023c891e2e0a91d68990d46b2caea5851efcd8d264e5d7fd5ba51f4cb79e",
            "87d138f6140cc6d88dc06aa3b9bf490e4216b4e716035bb89b0601cf727e4379",
            "4a4d3d245cb1d2d9af000bbb2066074d88c0f81d1c85c4bc760f44a8a0be7e6a",
            "9e2e9c046c8c02dc4101af631fbb492ce3efff95516012ce52c5fd4e2c5b980e",
            "9d3849255b93b86aeb0981c796db7c90b5a168ba277d72fd5d4990e02871aff3",
            "7a20dd54e33f5828052f75d5f695e7d7518b4c318d0aab381dfd277b7d3f9359",
        ),
    ),
)


def curation_public(suite_sha256: str, implementation_sha256: str) -> tuple[str, ...] | None:
    """Select only an exact reviewed byte pair, never a label or caller flag."""
    for implementation, function, suites in AUTHORIZATIONS:
        if implementation_sha256 == implementation and suite_sha256 in suites:
            return (function,)
    return None


def request_grammar(request: ExecutionRequest) -> str:
    prepared = prepare(request)
    return (
        CURATION_GRAMMAR_VERSION
        if curation_public(prepared.suite_sha256, prepared.implementation_sha256) is not None
        else GRAMMAR_VERSION
    )


class _CurationGrammar(_Grammar):
    def __init__(self, public: tuple[str, ...], tests: set[str], pytest_imported: bool) -> None:
        super().__init__(public, tests, pytest_imported)
        _require(not set(public) & {"type", "int"}, "reserved curation interface")
        self.reserved |= {"type", "int"}

    def assert_statement(self, node: ast.Assert, bound: set[str]) -> None:
        expression = node.test
        if (
            isinstance(expression, ast.Compare)
            and len(expression.ops) == 1
            and isinstance(expression.ops[0], ast.Is)
            and len(expression.comparators) == 1
            and isinstance(expression.comparators[0], ast.Name)
            and expression.comparators[0].id == "int"
            and isinstance(expression.left, ast.Call)
            and isinstance(expression.left.func, ast.Name)
            and expression.left.func.id == "type"
        ):
            call = expression.left
            _require(
                node.msg is None
                and len(call.args) == 1
                and not call.keywords
                and isinstance(call.args[0], ast.Name)
                and call.args[0].id in bound,
                "type assertion requires one bound local and no message",
            )
            return
        super().assert_statement(node, bound)


def admit_request_suite(request: ExecutionRequest, public_functions: tuple[str, ...]) -> SuiteAdmission:
    """Parse only; the registry, image and outer isolation remain separate requirements."""
    prepared = prepare(request)
    public = curation_public(prepared.suite_sha256, prepared.implementation_sha256)
    if public is None:
        return admit_suite(request.suite, public_functions)
    _require(public_functions == public, "curation public interface mismatch")
    return _admit_suite(request.suite, public_functions, _CurationGrammar, CURATION_GRAMMAR_VERSION)
