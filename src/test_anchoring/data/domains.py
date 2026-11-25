"""Finite, inert predicates and evaluator-only witness transports.

Registration is engineering preparation, never scientific approval. Predicates
follow the exposed public proposals pinned in the data-contract documentation.
"""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from . import evaluation_domains

LEGACY_DOMAIN = "integer_list_top_n_v1"
TUPLE_DOMAIN = "integer_tuple_and_v1"
EQUALITY_TREE_DOMAIN = "bounded_builtin_equality_v1"
_OUTPUTS = {
    LEGACY_DOMAIN: "integer_list",
    "natural_cubes_difference_v1": "integer",
    "integer_divisible_by_11_v1": "boolean",
    "next_palindrome_v1": "integer",
    "sorted_comparable_list_v1": "boolean",
    "digit_list_maximum_v1": "integer",
    "odd_values_string_v1": "string",
    "bounded_pair_products_v1": "numeric_list",
    TUPLE_DOMAIN: "integer_tuple",
    "odd_integer_list_v1": "integer_list",
    "remove_first_last_character_v1": "string",
    "bounded_bell_number_v1": "integer",
    "bounded_pair_differences_v1": "numeric_list",
    "bounded_lucas_number_v1": "integer",
    "bounded_doubling_sequences_v1": "integer",
    "bounded_odd_interval_sum_v1": "integer",
    "bounded_special_character_replacement_v1": "string",
    "bounded_integer_min_heap_v1": "boolean",
    "bounded_first_odd_integer_v1": "integer",
    EQUALITY_TREE_DOMAIN: "boolean",
}
DOMAIN_IDS = frozenset(_OUTPUTS) | evaluation_domains.DOMAIN_IDS


def _equality_tree_arguments(args: Any) -> bool:
    """Count node occurrences across roots at depth zero, excluding the vector.

    An active-path set rejects cycles while allowing shared acyclic values. Each
    occurrence consumes the same budget, so aliases cannot evade traversal bounds.
    """
    if (type(args) is not list and type(args) is not tuple) or len(args) != 2:
        return False
    selector, element = args
    if type(selector) is not list or len(selector) > 100:
        return False
    if any(type(item) is not type(element) for item in selector):
        return False
    remaining = 1000
    active: set[int] = set()

    def visit(value: Any, depth: int) -> bool:
        nonlocal remaining
        if depth > 8 or remaining == 0:
            return False
        remaining -= 1
        if type(value) is list:
            identity = id(value)
            # Each child needs at least one node; refuse before iterating.
            if identity in active or len(value) > remaining:
                return False
            active.add(identity)
            try:
                return all(visit(child, depth + 1) for child in value)
            finally:
                active.remove(identity)
        if type(value) is str:
            return len(value) <= 4096
        if type(value) is int or type(value) is float:
            return (type(value) is int or math.isfinite(value)) and -1_000_000 <= value <= 1_000_000
        return value is None or type(value) is bool

    return visit(selector, 0) and visit(element, 0)


def require_domain(domain_id: Any) -> None:
    if type(domain_id) is not str or domain_id not in DOMAIN_IDS:
        raise ValueError("Unsupported executable domain predicate")


def accepts_input(domain_id: str, args: Any) -> bool:
    """Inspect values without calling a reference or testing its result."""
    require_domain(domain_id)
    if domain_id in evaluation_domains.DOMAIN_IDS:
        return evaluation_domains.accepts_input(domain_id, args)
    if domain_id == EQUALITY_TREE_DOMAIN:
        return _equality_tree_arguments(args)
    if domain_id == LEGACY_DOMAIN:
        # Preserve the historical predicate, including its container acceptance.
        if not isinstance(args, (list, tuple)) or len(args) != 2:
            return False
        nums, n = args
        return (
            isinstance(nums, list)
            and all(type(v) is int for v in nums)
            and type(n) is int
            and 0 < n < len(nums)
        )
    if type(args) not in (list, tuple):
        return False
    if domain_id == "bounded_pair_differences_v1":
        return (
            len(args) == 2
            and all(
                type(values) is list
                and 1 <= len(values) <= 100
                and all(
                    type(v) in (int, float)
                    and (type(v) is not float or math.isfinite(v))
                    and abs(v) <= 1_000_000
                    for v in values
                )
                for values in args
            )
            and len(args[0]) == len(args[1])
        )
    if domain_id == "bounded_doubling_sequences_v1":
        return len(args) == 2 and all(type(v) is int and 1 <= v <= 202 for v in args)
    if domain_id == "bounded_odd_interval_sum_v1":
        return len(args) == 2 and all(type(v) is int for v in args) and 0 <= args[0] <= args[1] <= 100_001
    if domain_id == TUPLE_DOMAIN:
        return (
            len(args) == 2
            and all(type(v) is tuple and all(type(n) is int for n in v) for v in args)
            and len(args[0]) == len(args[1])
        )
    if domain_id == "remove_first_last_character_v1":
        return len(args) == 2 and all(type(v) is str for v in args) and bool(args[0]) and len(args[1]) == 1
    if domain_id == "bounded_pair_products_v1":
        if len(args) != 3:
            return False
        left, right, n = args
        return (
            all(
                type(values) is list
                and len(values) <= 100
                and all(
                    type(v) in (bool, int, float)
                    and (type(v) is not float or math.isfinite(v))
                    and abs(v) <= 1_000_000
                    for v in values
                )
                for values in (left, right)
            )
            and type(n) in (int, bool)
            and 0 <= n <= len(left) * len(right)
        )
    if len(args) != 1:
        return False
    value = args[0]
    if domain_id == "bounded_bell_number_v1":
        return type(value) is int and 0 <= value <= 108
    if domain_id == "bounded_lucas_number_v1":
        return type(value) is int and 0 <= value <= 33
    if domain_id == "bounded_special_character_replacement_v1":
        return type(value) is str and len(value) <= 4096
    if domain_id == "natural_cubes_difference_v1":
        return type(value) is int and value >= 0
    if domain_id == "integer_divisible_by_11_v1":
        return type(value) is int
    if domain_id == "next_palindrome_v1":
        return type(value) is int and 0 <= value < 10**100
    if domain_id == "odd_values_string_v1":
        return type(value) is str
    if type(value) is not list:
        return False
    if domain_id in {"bounded_integer_min_heap_v1", "bounded_first_odd_integer_v1"}:
        if len(value) > 100 or not all(type(v) is int and abs(v) <= 1_000_000 for v in value):
            return False
        return domain_id == "bounded_integer_min_heap_v1" or any(v % 2 for v in value)
    if domain_id == "digit_list_maximum_v1":
        return 1 <= len(value) <= 100 and all(type(v) is int and 0 <= v <= 9 for v in value)
    if domain_id == "odd_integer_list_v1":
        return all(type(v) is int for v in value)
    if domain_id == "sorted_comparable_list_v1":
        return all(type(v) is str for v in value) or all(
            type(v) is int or (type(v) is float and math.isfinite(v)) for v in value
        )
    return False


def accepts_output(domain_id: str, value: Any) -> bool:
    """Validate result types only; ordering and correctness need separate evidence."""
    require_domain(domain_id)
    if domain_id in evaluation_domains.DOMAIN_IDS:
        return evaluation_domains.accepts_output(domain_id, value)
    kind = _OUTPUTS[domain_id]
    if kind == "integer":
        return type(value) is int
    if kind == "boolean":
        return type(value) is bool
    if kind == "string":
        return type(value) is str
    if kind == "integer_tuple":
        return type(value) is tuple and all(type(v) is int for v in value)
    if kind == "numeric_list":
        return type(value) is list and all(
            type(v) is int or (type(v) is float and math.isfinite(v)) for v in value
        )
    if kind == "integer_list":
        return (isinstance(value, list) if domain_id == LEGACY_DOMAIN else type(value) is list) and all(
            type(v) is int for v in value
        )
    return False


def _bounded_json(value: Any, *, depth: int = 0) -> bool:
    """A witness limit, independent of a family's mathematical input domain."""
    if depth > 2:
        return False
    if type(value) is list:
        return len(value) <= 10_000 and all(_bounded_json(v, depth=depth + 1) for v in value)
    if type(value) is int:
        return value.bit_length() <= 4096
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is str:
        return len(value) <= 10_000
    return type(value) is bool


def _tuple_from_tag(value: Any) -> tuple[int, ...]:
    if (
        type(value) is not dict
        or set(value) != {"tuple"}
        or type(value["tuple"]) is not list
        or not _bounded_json(value["tuple"])
        or not all(type(v) is int for v in value["tuple"])
    ):
        raise ValueError("Tuple witness requires exactly a bounded integer tuple tag")
    return tuple(value["tuple"])


def decode_witness(domain_id: str, value: Any, *, arguments: bool = False) -> Any:
    """Decode selected domain transports; ordinary witnesses remain plain JSON.

    The legacy record keeps its historical unencoded validation. New witness
    vectors contain at most three arguments, each with at most 10,000 elements.
    """
    require_domain(domain_id)
    if domain_id in evaluation_domains.DOMAIN_IDS:
        return evaluation_domains.decode_witness(value, arguments=arguments)
    if domain_id == EQUALITY_TREE_DOMAIN:
        valid = (
            type(value) is list and accepts_input(domain_id, value)
            if arguments
            else accepts_output(domain_id, value)
        )
        if not valid:
            raise ValueError("Equality-tree witness requires bounded arguments or exact bool output")
        return deepcopy(value)
    if domain_id == LEGACY_DOMAIN:
        return deepcopy(value)
    if arguments and (type(value) is not list or len(value) > 3):
        raise ValueError("Witness arguments require a bounded JSON array")
    if domain_id == TUPLE_DOMAIN:
        if arguments:
            if len(value) != 2:
                raise ValueError("Tuple witness requires two arguments")
            return [_tuple_from_tag(v) for v in value]
        return _tuple_from_tag(value)
    if not _bounded_json(value):
        raise ValueError("Unsupported or unbounded witness value")
    return deepcopy(value)


def encode_witness(domain_id: str, value: Any, *, arguments: bool = False) -> Any:
    """Build the bounded JSON witness representation without changing records."""
    require_domain(domain_id)
    if domain_id in evaluation_domains.DOMAIN_IDS:
        return evaluation_domains.encode_witness(value, arguments=arguments)
    if domain_id == EQUALITY_TREE_DOMAIN:
        if arguments:
            if not accepts_input(domain_id, value):
                raise ValueError("Equality-tree witness requires bounded arguments")
            return deepcopy(list(value))
        return decode_witness(domain_id, value)
    if domain_id == TUPLE_DOMAIN:
        values = value if arguments else [value]
        if type(values) not in (list, tuple) or (arguments and len(values) != 2):
            raise ValueError("Tuple witness requires two arguments")
        if not all(type(v) is tuple for v in values):
            raise ValueError("Tuple witness requires actual tuples")
        encoded = [{"tuple": list(v)} for v in values]
        result = encoded if arguments else encoded[0]
    else:
        result = deepcopy(value)
    decode_witness(domain_id, result, arguments=arguments)
    return result


def same_typed_value(left: Any, right: Any) -> bool:
    """Python numeric equality alone loses primitive and container distinctions."""
    if type(left) is not type(right):
        return False
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(
            same_typed_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)
