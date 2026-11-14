"""Authored inert values exercise proposed computational boundaries only."""

import math
import unittest
from typing import Any

from src.test_anchoring.data.domains import (
    DOMAIN_IDS,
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


if __name__ == "__main__":
    unittest.main()
