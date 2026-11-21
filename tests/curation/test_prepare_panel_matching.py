"""Inert synthetic tokenizer fixtures for the finite T012 donor search."""

import json
import unittest
from typing import Any

from scripts.curation.prepare_panel_matching import MatchResult, match_task
from src.test_anchoring.inference.manifest import SEEDS, canonical, sha_text

PUBLIC = {
    "task_id": "inert-fixture",
    "split": "evaluation",
    "specification": "Return the supplied integer.",
    "entry_point": "identity",
    "signature": "identity(value)",
    "imports": ["from implementation import identity"],
    "domain": {"id": "integers", "description": "Integer inputs."},
    "output": "An integer.",
}


class InertTokenizer:
    def render(self, messages):
        return canonical(messages).decode()

    def encode(self, value):
        raw = value.encode()
        return [int.from_bytes(raw[i : i + 4], "big") for i in range(0, len(raw), 4)]


def sample(**overrides: Any) -> MatchResult:
    arguments: dict[str, Any] = {
        "public": PUBLIC,
        "b1": "bbbb",
        "b2": "cc" * 20,
        "unrelated": {"u2": "uuuu", "u1": "vv" * 20},
        "neutral": {"n2": "nn" * 20, "n1": "mmmm"},
        "category_index": 0,
        "category_rank": 0,
        "tokenizer": InertTokenizer(),
    }
    return match_task(**(arguments | overrides))


class PanelMatchingTests(unittest.TestCase):
    def test_uses_first_matching_ordered_pairs_and_retains_all_seeds_and_orders(self):
        result = sample()
        self.assertEqual(result["assignment"], {"unrelated": ("u2", "u1"), "neutral": ("n1", "n2")})
        self.assertEqual(
            [row["assignment"] for row in result["rejected"]],
            [
                {"unrelated": ("u1", "u2"), "neutral": ("n1", "n2")},
                {"unrelated": ("u1", "u2"), "neutral": ("n2", "n1")},
            ],
        )
        self.assertEqual(result["inventory_sha256"]["unrelated"]["u1"], sha_text("vv" * 20))
        self.assertTrue(all(set(row["failures"]) == set(SEEDS) for row in result["rejected"]))
        self.assertEqual(len(result["requests"]), 21)
        self.assertEqual(
            [r["block_order"] for r in result["requests"] if r["condition"] == "U2"],
            [[0, 1], [1, 0], [0, 1]],
        )
        for row in result["requests"]:
            bundle = json.loads(row["messages"][1]["content"])
            self.assertEqual(
                set(bundle), set(PUBLIC) | ({"implementation"} if row["condition"] != "A" else set())
            )
            if row["condition"] == "U1":
                self.assertEqual(bundle["implementation"], "uuuu")
        first = sample(unrelated={"u1": "aa" * 20, "u2": "aaaa", "u3": "zzzz"})["assignment"]
        assert first is not None
        self.assertEqual(first["unrelated"], ("u2", "u1"))

    def test_exhaustion_preserves_budget_refusals_and_never_returns_partial_requests(self):
        result = sample(neutral={"n1": "m" * 20000, "n2": "nnnn"})
        self.assertIsNone(result["assignment"])
        self.assertEqual(result["requests"], [])
        self.assertEqual(len(result["rejected"]), 4)
        for row in result["rejected"]:
            self.assertEqual(set(row["failures"]), set(SEEDS))
            self.assertTrue(all("never truncate" in reason for reason in row["failures"].values()))

    def test_malformed_input_and_tokenizer_error_abort_before_claiming_exhaustion(self):
        with self.assertRaisesRegex(ValueError, "reserved context delimiter"):
            sample(unrelated={"u1": "<<<CONTEXT BLOCK 1>>>"})
        with self.assertRaisesRegex(ValueError, "unexpected fields"):
            sample(public=PUBLIC | {"witness": "private"}, unrelated={})

        class BrokenTokenizer(InertTokenizer):
            def encode(self, value):
                raise ValueError("exact block/rendered token matching failed: B1/U1")

        with self.assertRaisesRegex(RuntimeError, "panel tokenizer encode failed") as caught:
            sample(tokenizer=BrokenTokenizer())
        self.assertIsInstance(caught.exception.__cause__, ValueError)
