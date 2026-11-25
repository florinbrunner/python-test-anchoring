"""Inert input predicates and bounded witness transport for authored evaluation data.

These families supply no source validation, execution evidence or human verdict.
Only their explicit IDs select this transport; historical domain routes are unchanged.
"""

from __future__ import annotations

import json
import math
from copy import deepcopy
from datetime import date
from typing import Any

_OUTPUTS = {
    "evaluation_positive_integer_to_integer_list_v1": "integer_list",
    "evaluation_json_list_value_to_list_v1": "json_list",
    "evaluation_string_list_to_integer_v1": "integer",
    "evaluation_json_list_to_tuple_pairs_v1": "json_tuple_list",
    "evaluation_json_sublists_value_to_integer_v1": "integer",
    "evaluation_numeric_list_triple_to_list_v1": "numeric_list",
    "evaluation_numeric_key_tuple_records_to_records_v1": "json_tuple_list",
    "evaluation_json_tuple_dictionary_to_tuple_v1": "dictionary_tuple",
    "evaluation_nonempty_numeric_list_to_integer_v1": "integer",
    "evaluation_numeric_list_to_integer_v1": "integer",
    "evaluation_rectangular_numeric_matrix_index_to_number_v1": "number",
    "evaluation_json_pair_rows_to_lists_v1": "json_list",
    "evaluation_json_tuple_rows_index_to_list_v1": "json_list",
    "evaluation_equal_typed_json_lists_to_integer_v1": "integer",
    "evaluation_integer_tuple_rows_divisor_to_tuples_v1": "integer_tuple_list",
    "evaluation_integer_to_integer_v1": "integer",
    "evaluation_string_list_length_to_strings_v1": "string_list",
    "evaluation_nonempty_integer_list_to_boolean_v1": "boolean",
    "evaluation_equal_integer_tuples_positive_divisors_v1": "numeric_tuple",
    "evaluation_primitive_dictionary_to_dictionary_v1": "dictionary",
    "evaluation_natural_string_to_string_list_v1": "string_list",
    "evaluation_json_list_to_list_v1": "json_list",
    "evaluation_string_integer_to_string_v1": "string",
    "evaluation_sorted_numeric_lists_rank_v1": "number",
    "evaluation_json_list_positive_stride_v1": "json_list",
    "evaluation_calendar_month_boolean_v1": "boolean",
    "evaluation_string_to_character_tuple_v1": "json_tuple",
    "evaluation_alphabetic_string_to_boolean_v1": "boolean",
    "evaluation_integer_to_boolean_v1": "boolean",
    "evaluation_nonempty_string_to_optional_character_v1": "optional_character",
    "evaluation_json_list_string_to_tuple_v1": "json_tuple",
    "evaluation_biparity_integer_list_v1": "integer",
    "evaluation_equal_arity_numeric_tuple_list_v1": "json_tuple_list",
    "evaluation_numeric_key_records_to_json_v1": "json",
    "evaluation_nonempty_numeric_pair_list_to_number_v1": "number",
    "evaluation_equal_numeric_lists_to_numeric_list_v1": "numeric_list",
    "evaluation_student_dictionary_v1": "student_dictionary",
    "evaluation_nonempty_string_to_integer_v1": "integer",
    "evaluation_nonempty_json_list_pair_to_list_v1": "json_list",
    "evaluation_numeric_record_list_count_to_records_v1": "json_tuple_list",
    "evaluation_json_tuple_and_value_to_boolean_v1": "boolean",
    "evaluation_integer_to_float_v1": "float",
    "evaluation_primitive_sublists_to_tuple_counts_v1": "tuple_counts",
    "evaluation_small_positive_integer_to_number_v1": "number",
    "evaluation_iso_date_to_string_v1": "string",
    "evaluation_tuple_list_pair_to_tuple_set_v1": "numeric_tuple_set",
    "evaluation_positive_number_to_number_v1": "number",
    "evaluation_nested_numeric_list_v1": "json_list",
    "evaluation_string_to_boolean_v1": "boolean",
    "evaluation_numeric_tuple_to_numeric_tuple_v1": "numeric_tuple",
    "evaluation_nonempty_numeric_lists_to_numeric_list_v1": "numeric_list",
    "evaluation_numeric_list_and_number_to_boolean_v1": "boolean",
    "evaluation_json_list_and_value_to_found_index_v1": "found_index",
    "evaluation_adjacent_tuple_to_dictionary_v1": "dictionary",
    "evaluation_biparity_numeric_list_v1": "number",
    "evaluation_decimal_natural_boolean_v1": "boolean",
    "evaluation_hashable_tuple_boolean_v1": "boolean",
    "evaluation_integer_division_v1": "number",
    "evaluation_integer_list_to_integer_list_v1": "integer_list",
    "evaluation_integer_list_to_integer_v1": "integer",
    "evaluation_integer_pair_v1": "integer",
    "evaluation_json_dictionary_to_integer_v1": "integer",
    "evaluation_json_list_pair_boolean_v1": "boolean",
    "evaluation_json_list_position_v1": "json",
    "evaluation_json_list_split_position_v1": "json_list",
    "evaluation_json_list_to_integer_v1": "integer",
    "evaluation_json_list_to_tuple_v1": "json_tuple",
    "evaluation_json_list_triple_to_list_v1": "json_list",
    "evaluation_natural_integer_v1": "integer",
    "evaluation_nonempty_list_of_lists_v1": "json_list",
    "evaluation_nonempty_numeric_list_v1": "number",
    "evaluation_nonempty_numeric_sequence_to_number_v1": "number",
    "evaluation_nonnegative_number_to_number_v1": "number",
    "evaluation_numeric_dictionary_to_pairs_v1": "numeric_pairs",
    "evaluation_numeric_list_boolean_v1": "boolean",
    "evaluation_numeric_list_pair_boolean_v1": "boolean",
    "evaluation_numeric_list_to_number_v1": "number",
    "evaluation_numeric_list_to_numeric_list_v1": "numeric_list",
    "evaluation_numeric_tuple_pair_to_tuple_v1": "numeric_tuple",
    "evaluation_positive_integer_tuple_to_integer_v1": "integer",
    "evaluation_positive_number_pair_to_float_v1": "float",
    "evaluation_positive_number_to_float_v1": "float",
    "evaluation_positive_integer_to_integer_v1": "integer",
    "evaluation_natural_to_dictionary_list_v1": "dictionary_list",
    "evaluation_sorted_numeric_list_length_value_v1": "boolean",
    "evaluation_string_list_and_string_to_boolean_v1": "boolean",
    "evaluation_string_to_optional_character_v1": "optional_character",
    "evaluation_string_to_string_list_v1": "string_list",
    "evaluation_string_v1": "string",
}
DOMAIN_IDS = frozenset(_OUTPUTS)


def _number(value: Any) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _scalar(value: Any) -> bool:
    return value is None or type(value) in (bool, int, str) or (type(value) is float and math.isfinite(value))


def _hashable(value: Any) -> bool:
    return _scalar(value) or (type(value) is tuple and all(_hashable(v) for v in value))


def _json(value: Any) -> bool:
    """Finite acyclic JSON-like builtins, without a semantic size/depth cap.

    Witness transport has its own finite byte/node limits below. Those limits
    must not narrow the mathematical input population. Use an explicit stack
    so the trusted predicate itself does not inherit Python recursion depth.
    """
    active: set[int] = set()
    pending = [(value, False)]
    while pending:
        item, leaving = pending.pop()
        if leaving:
            active.remove(id(item))
            continue
        if _scalar(item):
            continue
        if type(item) not in (list, dict) or id(item) in active:
            return False
        if type(item) is dict and not all(type(k) is str for k in item):
            return False
        active.add(id(item))
        pending.append((item, True))
        children = item.values() if type(item) is dict else item
        pending.extend((child, False) for child in children)
    return True


def _student_mapping(value: Any) -> bool:
    return type(value) is dict and all(
        type(k) is str and type(v) is tuple and len(v) == 2 and all(_number(x) for x in v)
        for k, v in value.items()
    )


def _numeric_tree(value: Any) -> bool:
    """Called only after the shared acyclic builtin check."""
    pending = [value]
    while pending:
        item = pending.pop()
        if type(item) is list:
            pending.extend(item)
        elif not _number(item):
            return False
    return True


def _numbers(value: Any, *, tuple_allowed: bool = False) -> bool:
    return type(value) in ((list, tuple) if tuple_allowed else (list,)) and all(_number(v) for v in value)


def accepts_input(domain_id: str, args: Any) -> bool:
    if domain_id not in DOMAIN_IDS:
        raise ValueError("Unknown evaluation domain")
    if type(args) not in (list, tuple) or not 1 <= len(args) <= 3:
        return False
    a = args[0]
    if domain_id == "evaluation_positive_integer_to_integer_list_v1":
        return len(args) == 1 and type(a) is int and a > 0
    if domain_id == "evaluation_equal_integer_tuples_positive_divisors_v1":
        return (
            len(args) == 2
            and all(type(v) is tuple and all(type(x) is int for x in v) for v in args)
            and len(a) == len(args[1])
            and all(x > 0 for x in args[1])
        )
    if domain_id == "evaluation_primitive_dictionary_to_dictionary_v1":
        return len(args) == 1 and type(a) is dict and all(_hashable(k) and _json(v) for k, v in a.items())
    if domain_id == "evaluation_natural_string_to_string_list_v1":
        return len(args) == 2 and type(a) is int and a >= 0 and type(args[1]) is str
    if domain_id == "evaluation_string_integer_to_string_v1":
        return len(args) == 2 and type(a) is str and type(args[1]) is int
    if domain_id == "evaluation_sorted_numeric_lists_rank_v1":
        return (
            len(args) == 3
            and all(_numbers(v) for v in args[:2])
            and all(all(x <= y for x, y in zip(v, v[1:], strict=False)) for v in args[:2])
            and type(args[2]) is int
            and 1 <= args[2] <= len(a) + len(args[1])
        )
    if domain_id == "evaluation_json_tuple_dictionary_to_tuple_v1":
        return (
            len(args) == 2
            and type(a) is tuple
            and _json(list(a))
            and type(args[1]) is dict
            and all(_hashable(k) and _json(v) for k, v in args[1].items())
        )
    if domain_id == "evaluation_integer_tuple_rows_divisor_to_tuples_v1":
        return (
            len(args) == 2
            and type(a) is list
            and all(type(row) is tuple and all(type(v) is int for v in row) for row in a)
            and type(args[1]) is int
            and args[1] > 0
        )
    if domain_id == "evaluation_equal_typed_json_lists_to_integer_v1":
        return (
            len(args) == 2
            and all(type(v) is list and _json(v) for v in args)
            and len(a) == len(args[1])
            and all(type(x) is type(y) for x, y in zip(a, args[1], strict=True))
        )
    if domain_id == "evaluation_json_tuple_rows_index_to_list_v1":
        return (
            len(args) == 2
            and type(a) is list
            and type(args[1]) is int
            and all(type(row) is tuple and _json(list(row)) and -len(row) <= args[1] < len(row) for row in a)
        )
    if domain_id == "evaluation_json_pair_rows_to_lists_v1":
        return (
            len(args) == 1
            and type(a) is list
            and bool(a)
            and all(type(row) is list and len(row) == 2 and _json(row) for row in a)
        )
    if domain_id == "evaluation_rectangular_numeric_matrix_index_to_number_v1":
        return (
            len(args) == 2
            and type(a) is list
            and bool(a)
            and _numbers(a[0])
            and bool(a[0])
            and all(_numbers(row) and len(row) == len(a[0]) for row in a)
            and type(args[1]) is int
            and -len(a[0]) <= args[1] < len(a[0])
        )
    if domain_id == "evaluation_numeric_list_triple_to_list_v1":
        return len(args) == 3 and all(_numbers(v) for v in args)
    if domain_id == "evaluation_json_sublists_value_to_integer_v1":
        return (
            len(args) == 2
            and type(a) is list
            and all(type(v) is list and _json(v) for v in a)
            and _json(args[1])
        )
    if domain_id == "evaluation_json_list_positive_stride_v1":
        return len(args) == 2 and type(a) is list and _json(a) and type(args[1]) is int and args[1] > 0
    if domain_id == "evaluation_calendar_month_boolean_v1":
        return len(args) == 1 and type(a) is int and 1 <= a <= 12
    if domain_id == "evaluation_alphabetic_string_to_boolean_v1":
        return len(args) == 1 and type(a) is str and a.isalpha()
    if domain_id in {"evaluation_integer_to_boolean_v1", "evaluation_integer_to_integer_v1"}:
        return len(args) == 1 and type(a) is int
    if domain_id == "evaluation_nonempty_string_to_optional_character_v1":
        return len(args) == 1 and type(a) is str and bool(a)
    if domain_id == "evaluation_json_list_string_to_tuple_v1":
        return len(args) == 2 and type(a) is list and _json(a) and type(args[1]) is str
    if domain_id == "evaluation_biparity_integer_list_v1":
        return (
            len(args) == 1
            and type(a) is list
            and all(type(v) is int for v in a)
            and any(v % 2 == 0 for v in a)
            and any(v % 2 != 0 for v in a)
        )
    if domain_id == "evaluation_equal_arity_numeric_tuple_list_v1":
        return (
            len(args) == 1
            and type(a) is list
            and bool(a)
            and type(a[0]) is tuple
            and all(type(v) is tuple and len(v) == len(a[0]) and all(_number(x) for x in v) for v in a)
        )
    if domain_id == "evaluation_numeric_key_records_to_json_v1":
        return (
            len(args) == 1
            and type(a) is list
            and bool(a)
            and all(type(v) is tuple and len(v) >= 2 and _number(v[1]) and _json(list(v)) for v in a)
        )
    if domain_id == "evaluation_numeric_key_tuple_records_to_records_v1":
        return (
            len(args) == 1
            and type(a) is list
            and all(type(v) is tuple and len(v) >= 2 and _number(v[1]) and _json(list(v)) for v in a)
        )
    if domain_id == "evaluation_nonempty_numeric_pair_list_to_number_v1":
        return (
            len(args) == 1
            and type(a) is list
            and bool(a)
            and all(type(v) is tuple and len(v) == 2 and all(_number(x) for x in v) for v in a)
        )
    if domain_id == "evaluation_equal_numeric_lists_to_numeric_list_v1":
        return len(args) == 2 and all(_numbers(v) for v in args) and len(a) == len(args[1])
    if domain_id == "evaluation_small_positive_integer_to_number_v1":
        return len(args) == 1 and type(a) is int and 1 <= a <= 2048
    if domain_id == "evaluation_integer_to_float_v1":
        return len(args) == 1 and type(a) is int and abs(a) <= 10**100
    if domain_id == "evaluation_nonempty_string_to_integer_v1":
        return len(args) == 1 and type(a) is str and bool(a)
    if domain_id == "evaluation_integer_pair_v1":
        return len(args) == 2 and all(type(v) is int for v in args)
    if domain_id == "evaluation_integer_division_v1":
        return len(args) == 2 and all(type(v) is int for v in args) and args[1] != 0
    if domain_id in {
        "evaluation_natural_integer_v1",
        "evaluation_decimal_natural_boolean_v1",
        "evaluation_positive_integer_to_integer_v1",
        "evaluation_natural_to_dictionary_list_v1",
    }:
        if len(args) != 1 or type(a) is not int or a < 0:
            return False
        return a >= 1 if domain_id == "evaluation_positive_integer_to_integer_v1" else True
    if domain_id in {
        "evaluation_positive_number_to_float_v1",
        "evaluation_positive_number_to_number_v1",
        "evaluation_positive_number_pair_to_float_v1",
        "evaluation_nonnegative_number_to_number_v1",
    }:
        count = 2 if domain_id == "evaluation_positive_number_pair_to_float_v1" else 1
        lower_inclusive = domain_id == "evaluation_nonnegative_number_to_number_v1"
        return len(args) == count and all(
            _number(v) and (v >= 0 if lower_inclusive else v > 0) and v <= 10**100 for v in args
        )
    if domain_id == "evaluation_iso_date_to_string_v1":
        if len(args) != 1 or type(a) is not str or len(a) != 10:
            return False
        if a[4] != "-" or a[7] != "-" or not all("0" <= c <= "9" for c in a[:4] + a[5:7] + a[8:]):
            return False
        try:
            date.fromisoformat(a)
        except ValueError:
            return False
        return True
    if domain_id in {
        "evaluation_string_v1",
        "evaluation_string_to_boolean_v1",
        "evaluation_string_to_string_list_v1",
        "evaluation_string_to_optional_character_v1",
        "evaluation_string_to_character_tuple_v1",
    }:
        return len(args) == 1 and type(a) is str
    if domain_id == "evaluation_nonempty_integer_list_to_boolean_v1":
        return len(args) == 1 and type(a) is list and bool(a) and all(type(v) is int for v in a)
    if domain_id == "evaluation_string_list_length_to_strings_v1":
        return len(args) == 2 and type(a) is list and all(type(v) is str for v in a) and type(args[1]) is int
    if domain_id == "evaluation_string_list_to_integer_v1":
        return len(args) == 1 and type(a) is list and all(type(v) is str for v in a)
    if domain_id == "evaluation_string_list_and_string_to_boolean_v1":
        return len(args) == 2 and type(a) is list and all(type(v) is str for v in a) and type(args[1]) is str
    if domain_id in {
        "evaluation_integer_list_to_integer_v1",
        "evaluation_integer_list_to_integer_list_v1",
    }:
        return len(args) == 1 and type(a) is list and all(type(v) is int for v in a)
    if domain_id in {
        "evaluation_nonempty_numeric_list_v1",
        "evaluation_nonempty_numeric_list_to_integer_v1",
        "evaluation_numeric_list_to_integer_v1",
        "evaluation_numeric_list_boolean_v1",
        "evaluation_numeric_list_to_numeric_list_v1",
        "evaluation_numeric_list_to_number_v1",
        "evaluation_biparity_numeric_list_v1",
        "evaluation_nonempty_numeric_sequence_to_number_v1",
    }:
        tuple_allowed = domain_id == "evaluation_nonempty_numeric_sequence_to_number_v1"
        if len(args) != 1 or not _numbers(a, tuple_allowed=tuple_allowed):
            return False
        if domain_id in {
            "evaluation_nonempty_numeric_list_v1",
            "evaluation_nonempty_numeric_list_to_integer_v1",
            "evaluation_nonempty_numeric_sequence_to_number_v1",
        }:
            return bool(a)
        if domain_id == "evaluation_numeric_list_to_number_v1":
            return len(a) <= 4096 and all(abs(v) <= 10**100 for v in a)
        if domain_id == "evaluation_biparity_numeric_list_v1":
            return (
                all(type(v) is int or v.is_integer() for v in a)
                and any(v % 2 == 0 for v in a)
                and any(v % 2 != 0 for v in a)
            )
        return True
    if domain_id == "evaluation_numeric_list_and_number_to_boolean_v1":
        return len(args) == 2 and _numbers(a) and _number(args[1])
    if domain_id == "evaluation_numeric_list_pair_boolean_v1":
        return len(args) == 2 and all(_numbers(v) for v in args)
    if domain_id == "evaluation_sorted_numeric_list_length_value_v1":
        return (
            len(args) == 3
            and _numbers(a)
            and type(args[1]) is int
            and args[1] == len(a)
            and _number(args[2])
            and all(left <= right for left, right in zip(a, a[1:], strict=False))
        )
    if domain_id == "evaluation_nonempty_numeric_lists_to_numeric_list_v1":
        return (
            len(args) == 1
            and type(a) is list
            and bool(a)
            and _json(a)
            and all(_numbers(v) and all(abs(x) <= 10**100 for x in v) for v in a)
        )
    if domain_id == "evaluation_numeric_record_list_count_to_records_v1":
        return (
            len(args) == 2
            and type(a) is list
            and all(type(v) is tuple and len(v) >= 2 and _number(v[1]) and _json(list(v)) for v in a)
            and type(args[1]) is int
            and 0 <= args[1] <= len(a)
        )
    if domain_id == "evaluation_student_dictionary_v1":
        return len(args) == 3 and _student_mapping(a) and all(_number(v) and v >= 0 for v in args[1:])
    if domain_id == "evaluation_numeric_dictionary_to_pairs_v1":
        return len(args) == 1 and type(a) is dict and all(type(k) is str and _number(v) for k, v in a.items())
    if domain_id in {
        "evaluation_json_list_to_integer_v1",
        "evaluation_json_list_to_tuple_pairs_v1",
        "evaluation_json_list_to_tuple_v1",
        "evaluation_json_list_to_list_v1",
        "evaluation_nonempty_list_of_lists_v1",
    }:
        if len(args) != 1 or type(a) is not list or not _json(a):
            return False
        return (
            bool(a) and all(type(v) is list for v in a)
            if domain_id == "evaluation_nonempty_list_of_lists_v1"
            else True
        )
    if domain_id in {
        "evaluation_json_list_and_value_to_found_index_v1",
        "evaluation_json_list_value_to_list_v1",
    }:
        return len(args) == 2 and type(a) is list and _json(a) and _json(args[1])
    if domain_id == "evaluation_nested_numeric_list_v1":
        return len(args) == 1 and type(a) is list and _json(a) and _numeric_tree(a)
    if domain_id == "evaluation_nonempty_json_list_pair_to_list_v1":
        return (
            len(args) == 2 and type(a) is list and bool(a) and all(type(v) is list and _json(v) for v in args)
        )
    if domain_id == "evaluation_json_dictionary_to_integer_v1":
        return len(args) == 1 and type(a) is dict and _json(a)
    if domain_id in {
        "evaluation_json_list_pair_boolean_v1",
        "evaluation_json_list_triple_to_list_v1",
    }:
        count = 2 if domain_id == "evaluation_json_list_pair_boolean_v1" else 3
        return len(args) == count and all(type(v) is list and _json(v) for v in args)
    if domain_id in {
        "evaluation_json_list_position_v1",
        "evaluation_json_list_split_position_v1",
    }:
        return (
            len(args) == 2
            and type(a) is list
            and _json(a)
            and type(args[1]) is int
            and (1 if domain_id == "evaluation_json_list_position_v1" else 0) <= args[1] <= len(a)
        )
    if domain_id == "evaluation_json_tuple_and_value_to_boolean_v1":
        return len(args) == 2 and type(a) is tuple and _json(list(a)) and _json(args[1])
    if domain_id == "evaluation_hashable_tuple_boolean_v1":
        return len(args) == 1 and type(a) is tuple and all(_scalar(v) for v in a)
    if domain_id == "evaluation_numeric_tuple_to_numeric_tuple_v1":
        return (
            len(args) == 1
            and type(a) is tuple
            and _numbers(a, tuple_allowed=True)
            and len(a) <= 4096
            and all(abs(v) <= 10**100 for v in a)
        )
    if domain_id == "evaluation_tuple_list_pair_to_tuple_set_v1":
        return len(args) == 2 and all(
            type(group) is list and all(type(v) is tuple and _numbers(v, tuple_allowed=True) for v in group)
            for group in args
        )
    if domain_id == "evaluation_numeric_tuple_pair_to_tuple_v1":
        return len(args) == 2 and all(type(v) is tuple and _numbers(v, tuple_allowed=True) for v in args)
    if domain_id == "evaluation_positive_integer_tuple_to_integer_v1":
        return len(args) == 1 and type(a) is tuple and bool(a) and all(type(v) is int and v > 0 for v in a)
    if domain_id == "evaluation_primitive_sublists_to_tuple_counts_v1":
        return (
            len(args) == 1
            and type(a) is list
            and all(type(v) is list and all(_scalar(x) for x in v) for v in a)
        )
    if domain_id == "evaluation_adjacent_tuple_to_dictionary_v1":
        return (
            len(args) == 1
            and type(a) is tuple
            and len(a) % 2 == 0
            and all(_scalar(v) for v in a[::2])
            and all(_json(v) for v in a[1::2])
        )
    return False


def accepts_output(domain_id: str, value: Any) -> bool:
    if domain_id not in DOMAIN_IDS:
        raise ValueError("Unknown evaluation domain")
    kind = _OUTPUTS[domain_id]
    if kind == "dictionary_tuple":
        return type(value) is tuple and all(
            _json(v) or (type(v) is dict and all(_hashable(k) and _json(x) for k, x in v.items()))
            for v in value
        )
    if kind == "found_index":
        return (
            type(value) is tuple
            and len(value) == 2
            and type(value[0]) is bool
            and type(value[1]) is int
            and value[1] >= -1
        )
    if kind == "integer":
        return type(value) is int
    if kind == "number":
        return _number(value)
    if kind == "float":
        return type(value) is float and math.isfinite(value)
    if kind == "boolean":
        return type(value) is bool
    if kind == "string":
        return type(value) is str
    if kind == "optional_character":
        return value is None or (type(value) is str and len(value) == 1)
    if kind == "json":
        return _json(value)
    if kind == "json_tuple":
        return type(value) is tuple and _json(list(value))
    if kind == "tuple_counts":
        return type(value) is dict and all(
            type(k) is tuple and all(_scalar(x) for x in k) and type(v) is int and v > 0
            for k, v in value.items()
        )
    if kind == "student_dictionary":
        return _student_mapping(value)
    if kind == "dictionary":
        return type(value) is dict and all(_hashable(k) and _json(v) for k, v in value.items())
    if kind == "integer_tuple_list":
        return type(value) is list and all(
            type(row) is tuple and all(type(v) is int for v in row) for row in value
        )
    if kind == "json_tuple_list":
        return type(value) is list and all(type(v) is tuple and _json(list(v)) for v in value)
    if kind == "numeric_pairs":
        return type(value) is list and all(
            type(v) is tuple and len(v) == 2 and type(v[0]) is str and _number(v[1]) for v in value
        )
    if kind == "numeric_tuple_set":
        return type(value) is set and all(type(v) is tuple and _numbers(v, tuple_allowed=True) for v in value)
    if kind == "numeric_tuple":
        return type(value) is tuple and _numbers(value, tuple_allowed=True)
    if type(value) is not list:
        return False
    if kind == "integer_list":
        return all(type(v) is int for v in value)
    if kind == "numeric_list":
        return _numbers(value)
    if kind == "string_list":
        return all(type(v) is str for v in value)
    if kind == "dictionary_list":
        return all(type(v) is dict and _json(v) for v in value)
    return _json(value) if kind == "json_list" else False


def decode_witness(value: Any, *, arguments: bool = False) -> Any:
    """Decode explicit tuple/dictionary tags, with bounded primitive-only leaves.

    Numeric/non-string keys use {"dict": [[key,value], ...]}; tuple values use
    {"tuple": [...]}. A literal dictionary colliding with either tag is escaped
    through a dict tag. Canonical encoding always tags dictionaries.
    """
    remaining = 4096

    def visit(item: Any, depth: int) -> Any:
        nonlocal remaining
        if depth > 8 or remaining == 0:
            raise ValueError("Evaluation witness node/depth bound")
        remaining -= 1
        if _scalar(item):
            if type(item) is int and item.bit_length() > 4096:
                raise ValueError("Evaluation witness integer bound")
            if type(item) is str and len(item) > 10_000:
                raise ValueError("Evaluation witness string bound")
            return deepcopy(item)
        if type(item) is list:
            if len(item) > remaining:
                raise ValueError("Evaluation witness list bound")
            return [visit(v, depth + 1) for v in item]
        if type(item) is not dict:
            raise ValueError("Unsupported evaluation witness type")
        if set(item) == {"tuple"}:
            if type(item["tuple"]) is not list:
                raise ValueError("Tuple witness requires a list tag")
            return tuple(visit(item["tuple"], depth + 1))
        if set(item) == {"set"}:
            if type(item["set"]) is not list:
                raise ValueError("Set witness requires a list tag")
            children = visit(item["set"], depth + 1)

            def hashable(child: Any) -> bool:
                return _scalar(child) or (type(child) is tuple and all(hashable(v) for v in child))

            result_set: set[Any] = set()
            for child in children:
                if not hashable(child) or child in result_set:
                    raise ValueError("Set witness member type or duplicate")
                result_set.add(child)
            return result_set
        if set(item) == {"dict"}:
            rows = item["dict"]
            if type(rows) is not list or len(rows) > remaining:
                raise ValueError("Dictionary witness requires bounded entries")
            result = {}
            for row in rows:
                if type(row) is not list or len(row) != 2:
                    raise ValueError("Dictionary witness entry arity")
                key, child = visit(row[0], depth + 1), visit(row[1], depth + 1)
                if not _hashable(key) or key in result:
                    raise ValueError("Dictionary witness key type or duplicate")
                result[key] = child
            return result
        if len(item) > remaining or any(type(k) is not str for k in item):
            raise ValueError("Plain witness dictionary requires string keys")
        return {k: visit(v, depth + 1) for k, v in item.items()}

    if arguments and (type(value) is not list or not 1 <= len(value) <= 3):
        raise ValueError("Evaluation witness requires one to three arguments")
    try:
        return visit(value, 0)
    except RecursionError as exc:
        raise ValueError("Cyclic evaluation witness") from exc


def encode_witness(value: Any, *, arguments: bool = False) -> Any:
    """Encode actual tuples and dictionary keys without stringifying their types."""
    active: set[int] = set()
    remaining = 4096

    def visit(item: Any, depth: int) -> Any:
        nonlocal remaining
        if depth > 8 or remaining == 0:
            raise ValueError("Evaluation witness node/depth bound")
        remaining -= 1
        if _scalar(item):
            return deepcopy(item)
        if type(item) not in (list, tuple, dict, set) or id(item) in active:
            raise ValueError("Unsupported or cyclic evaluation witness")
        active.add(id(item))
        try:
            if type(item) is set:
                children = [visit(v, depth + 1) for v in item]
                children.sort(key=lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False))
                return {"set": children}
            if type(item) is tuple:
                return {"tuple": [visit(v, depth + 1) for v in item]}
            if type(item) is dict:
                return {"dict": [[visit(k, depth + 1), visit(v, depth + 1)] for k, v in item.items()]}
            return [visit(v, depth + 1) for v in item]
        finally:
            active.remove(id(item))

    if arguments and (type(value) not in (list, tuple) or not 1 <= len(value) <= 3):
        raise ValueError("Evaluation witness requires one to three arguments")
    encoded = visit(list(value) if arguments else value, 0)
    decode_witness(encoded, arguments=arguments)
    return encoded
