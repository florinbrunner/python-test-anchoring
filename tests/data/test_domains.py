"""Authored inert values exercise proposed computational boundaries only."""

import json
import math
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.data import DataTask
from src.test_anchoring.data.domains import (
    DOMAIN_IDS,
    EQUALITY_TREE_DOMAIN,
    LEGACY_DOMAIN,
    TUPLE_DOMAIN,
    accepts_input,
    accepts_output,
    decode_witness,
    encode_witness,
    same_typed_value,
)

# domain, actual arguments, expected, deliberately different fixture result
CASES = (
    ("integer_list_top_n_v1", [[5, 5, 1], 2], [5, 5], [5, 1]),
    ("natural_cubes_difference_v1", [0], 0, 1),
    ("integer_divisible_by_11_v1", [-11], True, False),
    ("next_palindrome_v1", [99], 101, 99),
    ("sorted_comparable_list_v1", [[1, 1.5]], True, False),
    ("digit_list_maximum_v1", [[0, 1, 1]], 110, 101),
    ("odd_values_string_v1", ["a🧪b"], "ab", "a🧪"),
    ("bounded_pair_products_v1", [[True, 2.0], [3], True], [6.0], [3]),
    (TUPLE_DOMAIN, [(1, -2), (3, 1)], (1, 0), (1, 1)),
    ("odd_integer_list_v1", [[-3, 0, -3]], [-3, -3], [-3]),
    ("remove_first_last_character_v1", ["🧪a🧪", "🧪"], "a", "a🧪"),
    ("bounded_bell_number_v1", [0], 1, 0),
    ("bounded_pair_differences_v1", [[1, 2.5], [3, 1]], [-2, 1.5], [2, 1.5]),
    ("bounded_lucas_number_v1", [0], 2, 1),
    ("bounded_doubling_sequences_v1", [1, 2], 0, 1),
    ("bounded_odd_interval_sum_v1", [0, 0], 0, 1),
    ("bounded_special_character_replacement_v1", [" ,a.\t🧪"], "::a:\t🧪", "a"),
    ("bounded_integer_min_heap_v1", [[2, 1]], False, True),
    ("bounded_first_odd_integer_v1", [[2, -3, 5]], -3, 5),
    (EQUALITY_TREE_DOMAIN, [[None, None], None], True, False),
)


class DomainTests(unittest.TestCase):
    def test_registry_is_finite_and_every_family_roundtrips(self):
        self.assertEqual(DOMAIN_IDS, {case[0] for case in CASES})
        for domain, args, expected, buggy in CASES:
            with self.subTest(domain=domain):
                self.assertTrue(accepts_input(domain, args))
                for value, arguments in ((args, True), (expected, False), (buggy, False)):
                    encoded = encode_witness(domain, value, arguments=arguments)
                    self.assertTrue(
                        same_typed_value(value, decode_witness(domain, encoded, arguments=arguments))
                    )
                self.assertTrue(accepts_output(domain, expected))
                self.assertTrue(accepts_output(domain, buggy))
                self.assertFalse(same_typed_value(expected, buggy))

    def test_scalar_exact_types_arity_and_palindrome_bound(self):
        for domain in (
            "natural_cubes_difference_v1",
            "integer_divisible_by_11_v1",
            "next_palindrome_v1",
        ):
            for args in ([True], [1.0], [], [1, 2], {"n": 1}, None):
                self.assertFalse(accepts_input(domain, args))
        self.assertTrue(accepts_input("natural_cubes_difference_v1", [10**10_000]))
        self.assertFalse(accepts_input("natural_cubes_difference_v1", [-1]))
        self.assertTrue(accepts_input("integer_divisible_by_11_v1", [-1]))
        for value, accepted in ((0, True), (10**100 - 1, True), (10**100, False), (-1, False)):
            self.assertEqual(accepts_input("next_palindrome_v1", [value]), accepted)

    def test_added_scalar_and_interval_inclusive_bounds(self):
        value: Any
        args: Any
        for domain, upper in (("bounded_bell_number_v1", 108), ("bounded_lucas_number_v1", 33)):
            for value in (0, upper):
                self.assertTrue(accepts_input(domain, [value]))
            for value in (-1, upper + 1, True, 1.0):
                self.assertFalse(accepts_input(domain, [value]))
        domain = "bounded_doubling_sequences_v1"
        for args in ([1, 202], [202, 1], [202, 202]):
            self.assertTrue(accepts_input(domain, args))
        for args in ([0, 1], [1, 0], [203, 1], [1, 203], [True, 1], [1, 1.0]):
            self.assertFalse(accepts_input(domain, args))
        domain = "bounded_odd_interval_sum_v1"
        for args in ([0, 0], [0, 100_001], [100_001, 100_001]):
            self.assertTrue(accepts_input(domain, args))
        for args in ([-1, 1], [1, 0], [0, 100_002], [True, 1], [0, 1.0]):
            self.assertFalse(accepts_input(domain, args))

    def test_added_pair_differences_keep_types_lengths_and_finite_bounds(self):
        args: Any
        value: Any
        domain = "bounded_pair_differences_v1"
        for args in ([[10**6, -0.0], [-(10**6), 0]], [[0] * 100, [1.0] * 100]):
            self.assertTrue(accepts_input(domain, args))
        for args in (
            [[], []],
            [[1], []],
            [[1], [1, 2]],
            [[0] * 101, [0] * 101],
            [(1,), [1]],
            [[1], (1,)],
            [[True], [1]],
            [[1], [False]],
            [[10**6 + 1], [1]],
            [[1], [-(10**6) - 1]],
            [[math.inf], [1]],
            [[1], [math.nan]],
            [["1"], [1]],
        ):
            self.assertFalse(accepts_input(domain, args))
        for value in ([2_000_000, -2_000_000.0], [], [0.0, -0.0]):
            self.assertTrue(accepts_output(domain, value))
        for value in ([True], [math.nan], [math.inf], (1,), [[1]]):
            self.assertFalse(accepts_output(domain, value))

    def test_added_list_domains_do_not_test_heap_correctness(self):
        value: Any
        heap = "bounded_integer_min_heap_v1"
        odd = "bounded_first_odd_integer_v1"
        for value in ([], [1], [2, 1], [-(10**6), 10**6], [0] * 100):
            self.assertTrue(accepts_input(heap, [value]))
        for value in ([-3], [2, 3], [1] * 100):
            self.assertTrue(accepts_input(odd, [value]))
        for value in ([], [2, 4], [0] * 100):
            self.assertFalse(accepts_input(odd, [value]))
        for domain in (heap, odd):
            for value in ([1] * 101, [True], [1.0], [10**6 + 1], [-(10**6) - 1], (1,)):
                self.assertFalse(accepts_input(domain, [value]))

    def test_added_string_bound_counts_code_points_without_matching_content(self):
        value: Any
        domain = "bounded_special_character_replacement_v1"
        for value in ("", "🧪" * 4096, "e\u0301" * 2048, "\t\n:"):
            self.assertTrue(accepts_input(domain, [value]))
        for value in ("🧪" * 4097, "e\u0301" * 2048 + "x", b"", None):
            self.assertFalse(accepts_input(domain, [value]))

    def test_added_families_refuse_wrong_arity_subclasses_and_output_types(self):
        malformed: Any
        invalid: Any

        class IntSubclass(int):
            pass

        class FloatSubclass(float):
            pass

        class ListSubclass(list):
            pass

        class StrSubclass(str):
            pass

        for domain, args, expected, _ in CASES[11:19]:
            for malformed in ([], args + [0], {}, None, ListSubclass(args)):
                self.assertFalse(accepts_input(domain, malformed))
            for invalid in (None, {}, [True], IntSubclass(1), FloatSubclass(1), StrSubclass("x")):
                self.assertFalse(accepts_output(domain, invalid))
            self.assertFalse(accepts_output(domain, ListSubclass([1])))
            if type(expected) is int:
                self.assertFalse(accepts_output(domain, True))
                self.assertFalse(accepts_output(domain, 1.0))
            if type(expected) is bool:
                self.assertFalse(accepts_output(domain, 1))
        for domain in ("bounded_bell_number_v1", "bounded_lucas_number_v1"):
            self.assertFalse(accepts_input(domain, [IntSubclass(1)]))
        self.assertFalse(accepts_input("bounded_doubling_sequences_v1", [1, IntSubclass(1)]))
        self.assertFalse(accepts_input("bounded_odd_interval_sum_v1", [IntSubclass(0), 1]))
        self.assertFalse(accepts_input("bounded_special_character_replacement_v1", [StrSubclass("x")]))
        for value in (ListSubclass([1]), [IntSubclass(1)], [FloatSubclass(1)]):
            self.assertFalse(accepts_input("bounded_pair_differences_v1", [value, [1]]))
        for domain in ("bounded_integer_min_heap_v1", "bounded_first_odd_integer_v1"):
            self.assertFalse(accepts_input(domain, [ListSubclass([1])]))
            self.assertFalse(accepts_input(domain, [[IntSubclass(1)]]))

    def test_old_families_keep_their_witness_transport(self):
        for domain in DOMAIN_IDS - {LEGACY_DOMAIN, EQUALITY_TREE_DOMAIN}:
            for value in (None, {"unexpected": [1]}, [[[1]]], "x" * 10_001, 1 << 4096):
                with self.assertRaises(ValueError):
                    decode_witness(domain, value)

    def test_comparable_lists_do_not_test_sortedness(self):
        value: Any
        for value in ([], ["z", "a"], [1, -1.5, 2], [10**1000, 0.5]):
            self.assertTrue(accepts_input("sorted_comparable_list_v1", [value]))
        for value in ([True], [1, "a"], [math.inf], [math.nan], (1, 2), [[1]]):
            self.assertFalse(accepts_input("sorted_comparable_list_v1", [value]))

    def test_digits_and_odd_filter_have_distinct_empty_and_boolean_rules(self):
        value: Any
        for value in ([0] * 100, [9, 0, 9]):
            self.assertTrue(accepts_input("digit_list_maximum_v1", [value]))
        for value in ([], [0] * 101, [10], [-1], [True], [1.0], (1, 2)):
            self.assertFalse(accepts_input("digit_list_maximum_v1", [value]))
        self.assertTrue(accepts_input("odd_integer_list_v1", [[]]))
        self.assertTrue(accepts_input("odd_integer_list_v1", [[-3, 2, -3]]))
        self.assertFalse(accepts_input("odd_integer_list_v1", [[True]]))

    def test_string_code_points_and_empty_rules(self):
        self.assertTrue(accepts_input("odd_values_string_v1", [""]))
        self.assertTrue(accepts_input("remove_first_last_character_v1", ["a", "🧪"]))
        for args in (["", "a"], ["a", ""], ["a", "ab"], ["a", "e\u0301"], [1, "a"]):
            self.assertFalse(accepts_input("remove_first_last_character_v1", args))
        self.assertFalse(accepts_input("odd_values_string_v1", [b"a"]))

    def test_pair_products_keep_explicit_boolean_numeric_semantics(self):
        args: Any
        for args in (([], [], False), ([True], [False], True), ([10**6], [-(10**6)], 1)):
            self.assertTrue(accepts_input("bounded_pair_products_v1", args))
        for args in (
            ([1] * 101, [1], 1),
            ([10**6 + 1], [1], 1),
            ([math.inf], [1], 1),
            ([math.nan], [1], 1),
            ([1], [1], 1.0),
            ([1], [1], 2),
            ([], [], True),
            ([1], [1], -1),
            ((1,), [1], 1),
            (["1"], [1], 1),
        ):
            self.assertFalse(accepts_input("bounded_pair_products_v1", args))
        self.assertFalse(accepts_output("bounded_pair_products_v1", [True]))
        self.assertFalse(accepts_output("bounded_pair_products_v1", [math.inf]))

    def test_tuple_tags_do_not_accept_arrays_as_runtime_tuples(self):
        self.assertTrue(accepts_input(TUPLE_DOMAIN, [(), ()]))
        for args in ([[1], [2]], [(1,), ()], [(True,), (1,)]):
            self.assertFalse(accepts_input(TUPLE_DOMAIN, args))
        for value in ([1], {"list": [1]}, {"tuple": [True]}, {"tuple": [1], "other": []}, {"tuple": [[1]]}):
            with self.assertRaises(ValueError):
                decode_witness(TUPLE_DOMAIN, value)
        with self.assertRaises(ValueError):
            decode_witness("odd_integer_list_v1", {"tuple": [1]})
        with self.assertRaises(ValueError):
            encode_witness(TUPLE_DOMAIN, [1])
        self.assertFalse(accepts_output(TUPLE_DOMAIN, [1]))

    def test_witness_transport_bounds_and_type_aware_equality(self):
        value: Any
        for value in (None, {}, (1,), math.nan, math.inf, "a" * 10_001, 1 << 4096, [1] * 10_001):
            with self.assertRaises(ValueError):
                decode_witness("odd_values_string_v1", value)
        with self.assertRaises(ValueError):
            decode_witness("odd_integer_list_v1", [[1], [2], [3], [4]], arguments=True)
        with self.assertRaises(ValueError):
            decode_witness(TUPLE_DOMAIN, {"tuple": [1] * 10_001})
        for a, b in ((True, 1), (1, 1.0), ([1], (1,)), ([1], [1.0])):
            self.assertFalse(same_typed_value(a, b))

    def test_unknown_and_malformed_domains_fail_closed(self):
        domain: Any
        for domain in ("unknown", None, [], {}):
            for function in (accepts_input, accepts_output, decode_witness, encode_witness):
                with self.assertRaises(ValueError):
                    function(domain, [])

    def test_scalar_and_container_outputs_require_exact_declared_types(self):
        self.assertFalse(accepts_output("natural_cubes_difference_v1", True))
        self.assertFalse(accepts_output("next_palindrome_v1", 1.0))
        self.assertFalse(accepts_output("integer_divisible_by_11_v1", 1))
        self.assertFalse(accepts_output("sorted_comparable_list_v1", 0))
        self.assertFalse(accepts_output("odd_integer_list_v1", (1,)))
        self.assertFalse(accepts_output("odd_integer_list_v1", [True]))

        class ListSubclass(list):
            pass

        self.assertFalse(accepts_input("odd_integer_list_v1", [ListSubclass([1])]))
        self.assertFalse(accepts_output("odd_integer_list_v1", ListSubclass([1])))
        self.assertTrue(accepts_input("integer_list_top_n_v1", [ListSubclass([1, 2]), 1]))


ROOT = Path(__file__).resolve().parents[2]
FAMILIES = {
    "555": "natural_cubes_difference_v1",
    "77": "integer_divisible_by_11_v1",
    "100": "next_palindrome_v1",
    "567": "sorted_comparable_list_v1",
}


class DevelopmentDomainTests(unittest.TestCase):
    def test_scalar_domains_distinguish_zero_sign_bool_and_digit_limit(self):
        invalid: list[Any] = [None, {}, [], [0, 1], [True], [False], [1.0], ["1"]]
        for family in FAMILIES.values():
            for bad in invalid:
                with self.subTest(family=family, bad=bad):
                    self.assertFalse(accepts_input(family, bad))
        self.assertTrue(accepts_input(FAMILIES["555"], [0]))
        self.assertTrue(accepts_input(FAMILIES["555"], [10**1000]))
        self.assertFalse(accepts_input(FAMILIES["555"], [-1]))
        self.assertTrue(accepts_input(FAMILIES["77"], [-(10**1000)]))
        self.assertTrue(accepts_input(FAMILIES["77"], [0]))
        self.assertTrue(accepts_input(FAMILIES["100"], [10**100 - 1]))
        self.assertFalse(accepts_input(FAMILIES["100"], [10**100]))
        self.assertFalse(accepts_input(FAMILIES["100"], [-1]))
        self.assertFalse(accepts_input(FAMILIES["100"], [10**10000]))

    def test_comparable_list_domain_does_not_require_the_input_to_be_sorted(self):
        family = FAMILIES["567"]
        for values in [[], [1], [2, 1], [1, 1], [1, 1.5, -2], ["z", "a"], ["", "é"], [10**1000, 0.0]]:
            with self.subTest(values=values):
                self.assertTrue(accepts_input(family, [values]))
        for values in [
            [True],
            [1, "1"],
            [None],
            [float("nan")],
            [float("inf")],
            [-float("inf")],
            (1, 2),
            {1, 2},
            [[1]],
        ]:
            with self.subTest(values=values):
                self.assertFalse(accepts_input(family, [values]))

    def test_outputs_require_exact_declared_type_and_unknown_families_refuse(self):
        for family in [FAMILIES["555"], FAMILIES["100"]]:
            self.assertTrue(accepts_output(family, 0))
            for value in [False, True, 0.0, [], "0", None]:
                self.assertFalse(accepts_output(family, value))
        for family in [FAMILIES["77"], FAMILIES["567"]]:
            self.assertTrue(accepts_output(family, False))
            self.assertTrue(accepts_output(family, True))
            for value in [0, 1, "True", [], None]:
                self.assertFalse(accepts_output(family, value))
        self.assertTrue(accepts_output("integer_list_top_n_v1", [1, -1]))
        self.assertFalse(accepts_output("integer_list_top_n_v1", [True]))
        for function, value in [(accepts_input, [1]), (accepts_output, 1)]:
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                function("unregistered", value)

    def test_actual_original_input_partition_matches_disclosed_packet_without_execution(self):
        for number, family in FAMILIES.items():
            with self.subTest(number=number):
                root = ROOT / "records/curation/development-v1/candidates"
                source = json.loads((root / f"mbpp-{number}-upstream.json").read_text())
                packet = json.loads((root / f"mbpp-{number}-reference-review.json").read_text())
                cases = source["base_input"] + source["plus_input"]
                outside = [i for i, args in enumerate(cases) if not accepts_input(family, args)]
                self.assertEqual(
                    outside, [r["position"] for r in packet["upstream_inputs"]["outside_curated_domain"]]
                )
                self.assertEqual(len(cases) - len(outside), packet["upstream_inputs"]["curated_in_domain"])

    def test_scalar_witness_schema_does_not_open_the_human_gate(self):
        template = json.loads((ROOT / "records/curation/mbpp-4-development.json").read_text())
        # Deliberately inert schema fixture, not a candidate reference or defect.
        for family, args, expected, other in [
            (FAMILIES["555"], [0], 0, 1),
            (FAMILIES["77"], [0], True, False),
            (FAMILIES["100"], [0], 1, 2),
            (FAMILIES["567"], [[]], True, False),
        ]:
            with self.subTest(family=family):
                record = deepcopy(template)
                record["reviews"] = []
                record["public"].update(
                    entry_point="inert_schema_fixture", signature="inert_schema_fixture(value)"
                )
                record["public"]["domain"] = {"id": family, "description": "Synthetic schema fixture only"}
                inert = 'def inert_schema_fixture(value):\n    raise RuntimeError("must never execute")\n'
                record["evaluator"]["reference"] = inert
                record["evaluator"]["designated_bug"]["source"] = inert
                record["evaluator"]["witness"].update(args=args, expected=expected, buggy_expected=other)
                task = DataTask(record)
                self.assertFalse(task.approved)
                self.assertTrue(task.in_domain(args))
                with self.assertRaisesRegex(ValueError, "Two human"):
                    task.generation_bundle("A")
                record["evaluator"]["witness"]["expected"] = 1 if type(expected) is bool else True
                with self.assertRaisesRegex(ValueError, "result type"):
                    DataTask(record)


class EqualityTreeTests(unittest.TestCase):
    """Only authored values; these tests do not evaluate a research reference."""

    def nested(self, value: Any, lists: int) -> Any:
        for _ in range(lists):
            value = [value]
        return value

    def test_empty_selector_exact_types_and_mixed_nested_values(self):
        element: Any
        for element in (None, False, 1, -0.0, "🧪", [], [None, True, 1, 1.0, "x", []]):
            for selector in ([], [element], [element] * 100):
                self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [selector, element]))
        for args in ([[1], True], [[True], 1], [[1], 1.0], [[1.0], 1], [[None], []]):
            self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, args))
        # Membership checks exact top-level types, not equality of values or children.
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [[[1, None], [False]], ["x"]]))

    def test_depth_roots_and_selector_container_count(self):
        at_eight = self.nested(None, 8)
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [[], at_eight]))
        self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [[], [at_eight]]))
        at_seven = self.nested(None, 7)
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [[at_seven], at_seven]))
        self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [[at_eight], at_seven]))

    def test_aggregate_node_limit_and_alias_occurrences(self):
        shared = [None] * 100
        # Selector: 1 + 9 * 101 = 910; element: 1 + 89 = 90.
        args = [[shared] * 9, [False] * 89]
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, args))
        encoded = encode_witness(EQUALITY_TREE_DOMAIN, args, arguments=True)
        self.assertTrue(
            accepts_input(EQUALITY_TREE_DOMAIN, decode_witness(EQUALITY_TREE_DOMAIN, encoded, arguments=True))
        )
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [args[0], [False] * 88]))
        self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [args[0], [False] * 90]))
        # Individually small arguments must still share one budget.
        self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [[shared] * 5, [None] * 494]))
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [[shared], shared]))
        # An empty list is a node too: 1 + 100 * 1 + 899 = 1000.
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [[[]] * 100, [None] * 898]))
        self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [[[]] * 100, [None] * 899]))

    def test_cycles_and_exponential_alias_graphs_fail_before_copying(self):
        direct: list[Any] = []
        direct.append(direct)
        indirect: list[Any] = []
        child = [indirect]
        indirect.append(child)
        fanout: Any = None
        for _ in range(8):
            fanout = [fanout] * 100
        deep = self.nested(None, 2000)
        huge = [None] * 100_000
        for args in ([[], direct], [[direct], []], [[], indirect], [[], fanout], [[], deep], [[], huge]):
            with (
                self.subTest(kind=id(args)),
                patch(
                    "src.test_anchoring.data.domains.deepcopy",
                    side_effect=AssertionError("copied invalid value"),
                ),
            ):
                self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, args))
                for transport in (encode_witness, decode_witness):
                    with self.assertRaises(ValueError):
                        transport(EQUALITY_TREE_DOMAIN, args, arguments=True)

    def test_bounds_and_wrong_arity(self):
        args: Any
        element: Any
        for element in (-1_000_000, 1_000_000, -1_000_000.0, 1_000_000.0, "🧪" * 4096):
            self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, [[element], element]))
        for element in (
            -1_000_001,
            1_000_001,
            -1_000_000.01,
            1_000_000.01,
            1 << 100_000,
            math.nan,
            math.inf,
            -math.inf,
            "🧪" * 4097,
            {},
            (),
            b"",
            object(),
        ):
            self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [[], element]))
            self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, [[element], element]))
        for args in (None, {}, [], [[], None, 0], [()], [(), None], [[None] * 101, None]):
            self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, args))
        self.assertTrue(accepts_input(EQUALITY_TREE_DOMAIN, ([], None)))
        with self.assertRaises(ValueError):
            decode_witness(EQUALITY_TREE_DOMAIN, ([], None), arguments=True)

    def test_custom_objects_and_subclasses_never_run_hooks(self):
        args: Any

        class HostileMeta(type):
            def __eq__(cls, other):
                raise AssertionError("custom metaclass equality")

        class HostileClass(metaclass=HostileMeta):
            pass

        class Hooks:
            def __eq__(self, other):
                raise AssertionError("custom equality")

            def __deepcopy__(self, memo):
                raise AssertionError("custom deepcopy")

            def __bool__(self):
                raise AssertionError("custom truthiness")

        class IntSubclass(Hooks, int):
            pass

        class FloatSubclass(Hooks, float):
            pass

        class StrSubclass(Hooks, str):
            pass

        class ListSubclass(Hooks, list):
            def __len__(self):
                raise AssertionError("custom length")

            def __iter__(self):
                raise AssertionError("custom iteration")

        for value in (
            HostileClass(),
            Hooks(),
            IntSubclass(1),
            FloatSubclass(1),
            StrSubclass("x"),
            ListSubclass(),
        ):
            self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, value))
            for args in ([[], value], [[value], value], [[], [value]], [value, None]):
                self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, args))
                for transport in (encode_witness, decode_witness):
                    with self.assertRaises(ValueError):
                        transport(EQUALITY_TREE_DOMAIN, args, arguments=True)
            for transport in (encode_witness, decode_witness):
                with self.assertRaises(ValueError):
                    transport(EQUALITY_TREE_DOMAIN, value)
        self.assertFalse(accepts_input(EQUALITY_TREE_DOMAIN, ListSubclass()))

    def test_roundtrip_preserves_values_signed_zero_and_source(self):
        element = [None, True, 1, -0.0, 0.0, "🧪", self.nested(False, 6)]
        args = ([element], element)
        for vector in (list(args), args):
            encoded = encode_witness(EQUALITY_TREE_DOMAIN, vector, arguments=True)
            self.assertIs(type(encoded), list)
            decoded = decode_witness(
                EQUALITY_TREE_DOMAIN, json.loads(json.dumps(encoded, allow_nan=False)), arguments=True
            )
            self.assertTrue(same_typed_value(list(vector), decoded))
            for value in (encoded, decoded):
                self.assertEqual(math.copysign(1.0, value[1][3]), -1.0)
                self.assertEqual(math.copysign(1.0, value[1][4]), 1.0)
            decoded[1][0] = "changed"
            self.assertIsNone(element[0])
            self.assertIsNone(encoded[1][0])
        for value in (True, False):
            self.assertIs(
                decode_witness(EQUALITY_TREE_DOMAIN, encode_witness(EQUALITY_TREE_DOMAIN, value)), value
            )
        for value in (None, 0, 1, 1.0, [], "True", {}):
            self.assertFalse(accepts_output(EQUALITY_TREE_DOMAIN, value))
            for transport in (encode_witness, decode_witness):
                with self.assertRaises(ValueError):
                    transport(EQUALITY_TREE_DOMAIN, value)


if __name__ == "__main__":
    unittest.main()
