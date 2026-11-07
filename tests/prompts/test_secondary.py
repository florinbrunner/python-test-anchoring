from __future__ import annotations

import importlib.util
import json
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from src.test_anchoring.execution.permitted import (
    APPROVED_EXCEPTIONS,
    GRAMMAR_VERSION,
    MAX_AST_DEPTH,
    MAX_AST_NODES,
    PRIMITIVE_TYPES,
    PURE_BUILTINS,
    PYTEST_MODULE_NAMES,
    SuiteRejected,
    admit_suite,
)
from src.test_anchoring.execution.preparation import MAX_INPUT_BYTES
from src.test_anchoring.inference.manifest import SEEDS, SETTINGS, canonical, digest, make_manifest

ROOT = Path(__file__).resolve().parents[2]
# unittest discovery names this test package "prompts"; load the owned production
# module by its exact path so the two packages cannot shadow one another.
SPEC = importlib.util.spec_from_file_location("secondary_prompt_contract", ROOT / "prompts/secondary.py")
assert SPEC is not None and SPEC.loader is not None
SECONDARY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SECONDARY)
CONDITIONS = SECONDARY.CONDITIONS
block_order = SECONDARY.block_order
instructions = SECONDARY.instructions
prepare_task = SECONDARY.prepare_task
require_exact_reuse = SECONDARY.require_exact_reuse


class ChunkTokenizer:
    """Synthetic four-byte tokens, never evidence about a model tokenizer.

    This bounded fixture accommodates the full grammar appendix. Budget-boundary
    tests still force exactly 4096/4097 tokens independently of text length.
    """

    def __init__(self):
        self.calls = 0

    def render(self, messages):
        self.calls += 1
        return canonical(messages).decode()

    def encode(self, value):
        self.calls += 1
        raw = value.encode()
        return [int.from_bytes(raw[i : i + 4], "big") for i in range(0, len(raw), 4)]


def fixture():
    return {
        "public": {
            "task_id": "inert-fixture",
            "split": "evaluation",
            "specification": "Return the supplied integer.",
            "entry_point": "identity",
            "signature": "identity(value)",
            "imports": ["from implementation import identity"],
            "domain": {"id": "integers", "description": "Integer inputs."},
            "output": "An integer.",
        },
        "contexts": {
            "B1": ["bbbb"],
            "U1": ["uuuu"],
            "N1": ["nnnn"],
            "B2-context": ["bbbb", "cccccc"],
            "U2": ["uuuu", "vvvvvv"],
            "N2": ["nnnn", "mmmmmm"],
        },
        "purpose": "evaluation",
        "category_index": 0,
        "category_rank": 0,
        "seed": 11,
        "tokenizer": ChunkTokenizer(),
    }


def model():
    return {
        "id": "inert-model",
        "revision": "a" * 40,
        "tokenizer_revision": "b" * 40,
        "chat_template_sha256": digest("inert-template"),
        "environment_sha256": digest("inert-environment"),
    }


class PreparationTests(unittest.TestCase):
    def test_shared_grammar_appendix_is_bound_to_admission_contract(self):
        base = instructions()["base"]
        config = json.loads((ROOT / "config/secondary.json").read_text())["suite_grammar"]
        decision = json.loads((ROOT / config["decision"]).read_text())
        self.assertEqual(config["source"], decision["implementation_status"]["component"])
        self.assertEqual(config["version"], GRAMMAR_VERSION)
        self.assertIn(f"Permitted format: {GRAMMAR_VERSION}.", base)
        self.assertIn(f"Pure builtins: {', '.join(sorted(PURE_BUILTINS))}.", base)
        self.assertIn(f"Approved exceptions: {', '.join(sorted(APPROVED_EXCEPTIONS))}.", base)
        self.assertIn(f"collection/hook names: {', '.join(sorted(PYTEST_MODULE_NAMES))}.", base)
        primitives = ["None" if kind is type(None) else kind.__name__ for kind in PRIMITIVE_TYPES]
        self.assertIn(f"primitive scalar values are {', '.join(primitives[:-1])} and {primitives[-1]}", base)
        self.assertIn(
            f"{MAX_INPUT_BYTES:,} bytes, {MAX_AST_NODES:,} AST nodes and AST depth {MAX_AST_DEPTH}", base
        )

    def test_new_grammar_guidance_matches_trusted_parse_only_examples(self):
        # These authored strings are parsed by the existing admission component.
        # They are never imported, collected, evaluated or executed on the host.
        prefix = "from implementation import identity\nimport pytest\n"
        accepted = (
            prefix + "@pytest.mark.parametrize(['value'], [(1,), (2,)])\n"
            "def test_values(value):\n"
            "    actual = identity(value)\n"
            "    assert actual == pytest.approx(1.0)\n"
            "    with pytest.raises(ValueError):\n"
            "        identity(-1)\n"
        )
        self.assertEqual(admit_suite(accepted.encode(), ("identity",)).predicted_cases, 2)
        rejected = [
            "def test_value() -> None:\n    assert identity(1) == 1\n",
            "def test_value():\n    assert isinstance(identity(1), int)\n",
            "def test_value():\n    assert identity('a').upper() == 'A'\n",
            "def test_value():\n    with pytest.raises(RuntimeError):\n        identity(-1)\n",
            "def test_value():\n    assert identity(1) == pytest.approx(1, rel=0.1)\n",
            "@pytest.mark.parametrize(['value'], [1])\ndef test_value(value):\n    assert value\n",
            "def test_value():\n    request = identity(1)\n    assert request\n",
        ]
        for source in rejected:
            with self.subTest(source=source), self.assertRaises(SuiteRejected):
                admit_suite((prefix + source).encode(), ("identity",))

    def test_complete_panel_order_balance_and_counts(self):
        orders: Counter[tuple[int, int]] = Counter()
        cells = []
        for category in range(4):
            category_orders: Counter[tuple[int, int]] = Counter()
            for rank in range(3):
                task_orders = set()
                for seed in SEEDS:
                    args = fixture()
                    args.update(category_index=category, category_rank=rank, seed=seed)
                    args["public"]["task_id"] = f"inert-{category}-{rank}"
                    rows = prepare_task(**args)
                    self.assertEqual(tuple(row["condition"] for row in rows), CONDITIONS)
                    self.assertEqual(len({row["messages"][0]["content"] for row in rows}), 1)
                    order = block_order(category, rank, seed)
                    orders[order] += 1
                    category_orders[order] += 1
                    task_orders.add(order)
                    doubles = rows[4:]
                    for row in doubles:
                        self.assertEqual(row["block_order"], list(order))
                        body = json.loads(row["messages"][1]["content"])["implementation"]
                        expected = args["contexts"][row["condition"]][order[0]]
                        self.assertTrue(body.startswith(f"<<<CONTEXT BLOCK 1>>>\n{expected}\n"))
                    cells.extend(rows)
                self.assertEqual(task_orders, {(0, 1), (1, 0)})
            self.assertEqual(sorted(category_orders.values()), [4, 5])
        self.assertEqual(dict(orders), {(0, 1): 18, (1, 0): 18})
        self.assertEqual(len(cells), 252)
        self.assertEqual(sum(row["condition"] in {"A", "B1"} for row in cells), 72)
        config = json.loads((ROOT / "config/secondary.json").read_text())
        self.assertEqual(config["additional_generations"], 252 - 72)
        self.assertEqual(config["additional_max_output_tokens"], 180 * 4096)
        self.assertIsNone(config["actual_tokenizer_feasibility"])
        self.assertFalse(config["generation_authorized"])

    def test_evaluator_fields_rejected_before_any_tokenizer_call(self):
        for field in ("reference", "witness", "hidden_tests", "execution_feedback", "human_reviews"):
            for location in ("public", "domain", "contexts"):
                args = fixture()
                target = args["public"]["domain"] if location == "domain" else args[location]
                target[field] = "private evaluator sentinel"
                with self.subTest(field=field, location=location), self.assertRaises(ValueError):
                    prepare_task(**args)
                self.assertEqual(args["tokenizer"].calls, 0)

    def test_all_contexts_validated_before_rendering(self):
        changes = [
            ("N2", ["nnnn"]),
            ("N2", ["nnnn", {"witness": "private"}]),
            ("U2", ["xxxx", "vvvvvv"]),
            ("B2-context", ["bbbb", "bbbb"]),
            ("N2", ["nnnn", "<<<CONTEXT BLOCK 1>>> forged"]),
        ]
        for condition, bodies in changes:
            args = fixture()
            args["contexts"][condition] = bodies
            with self.subTest(condition=condition, bodies=bodies), self.assertRaises(ValueError):
                prepare_task(**args)
            self.assertEqual(args["tokenizer"].calls, 0)

    def test_isolated_equality_does_not_replace_rendered_matching(self):
        class BoundaryTokenizer(ChunkTokenizer):
            def encode(self, value):
                tokens = super().encode(value)
                return tokens + ([1] if value.startswith("[") and "uuuu" in value else [])

        args = fixture()
        args["tokenizer"] = BoundaryTokenizer()
        with self.assertRaisesRegex(ValueError, "matching failed"):
            prepare_task(**args)

    def test_equal_full_counts_do_not_hide_unbalanced_slots(self):
        class FixedChatTokenizer(ChunkTokenizer):
            def encode(self, value):
                return [1] * 100 if value.startswith("[") else super().encode(value)

        args = fixture()
        args["tokenizer"] = FixedChatTokenizer()
        args["contexts"]["U2"][1] = "too long for its slot"
        with self.assertRaisesRegex(ValueError, "matching failed"):
            prepare_task(**args)

    def test_exact_context_budget_and_invalid_token_ids(self):
        class BudgetTokenizer(ChunkTokenizer):
            size = 4096

            def encode(self, value):
                return [1] * self.size if value.startswith("[") else super().encode(value)

        args = fixture()
        tokenizer = BudgetTokenizer()
        args["tokenizer"] = tokenizer
        self.assertEqual(prepare_task(**args)[0]["prompt_tokens"], 4096)
        tokenizer.size = 4097
        with self.assertRaisesRegex(ValueError, "never truncate"):
            prepare_task(**args)

        class BadTokenizer(ChunkTokenizer):
            def __init__(self, result):
                super().__init__()
                self.result = result

            def encode(self, value):
                return self.result

        for tokens in ([], [True], [-1], (1, 2)):
            args["tokenizer"] = BadTokenizer(tokens)
            with self.subTest(tokens=tokens), self.assertRaisesRegex(ValueError, "integer token IDs"):
                prepare_task(**args)

    def test_primary_a_b_parity_and_changed_instruction_rejection(self):
        args = fixture()
        secondary = prepare_task(**args)
        bundles = []
        for condition in ("A", "B", "C", "D"):
            public = deepcopy(args["public"])
            if condition in {"B", "D"}:
                public["implementation"] = args["contexts"]["B1"][0]
            bundles.append({"condition": condition, "material_sha256": digest("inert"), "bundle": public})
        kwargs = {
            "run_id": "inert",
            "purpose": "evaluation",
            "model": model(),
            "bundles": bundles,
            "instructions": instructions(),
            "tokenizer": args["tokenizer"],
        }
        primary = make_manifest(**kwargs)
        reuse_args = {
            "primary_model": model(),
            "secondary_model": model(),
            "primary_settings": dict(SETTINGS),
            "secondary_settings": dict(SETTINGS),
        }
        for original, replacement in (
            (primary["requests"][0], secondary[0]),
            (primary["requests"][3], secondary[1]),
        ):
            require_exact_reuse(original, replacement, **reuse_args)
            for field, value in (("seed", 22), ("prompt", "different bytes"), ("prompt_token_ids", [1])):
                changed = deepcopy(replacement)
                changed[field] = value
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "exact"):
                    require_exact_reuse(original, changed, **reuse_args)
        self.assertEqual(
            primary["requests"][6]["messages"][0]["content"],
            instructions()["base"] + "\n\n" + instructions()["critical"],
        )
        kwargs["instructions"] = json.loads((ROOT / "config/inference/prompt-contract.json").read_text())
        old_primary = make_manifest(**kwargs)
        with self.assertRaisesRegex(ValueError, "exact"):
            require_exact_reuse(old_primary["requests"][0], secondary[0], **reuse_args)
        for field in ("revision", "tokenizer_revision", "chat_template_sha256", "environment_sha256"):
            changed_args = deepcopy(reuse_args)
            changed_args["secondary_model"][field] = "c" * len(model()[field])
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "model/settings"):
                require_exact_reuse(primary["requests"][0], secondary[0], **changed_args)
        changed_args = deepcopy(reuse_args)
        changed_args["secondary_settings"]["max_tokens"] = 2048
        with self.assertRaisesRegex(ValueError, "model/settings"):
            require_exact_reuse(primary["requests"][0], secondary[0], **changed_args)
