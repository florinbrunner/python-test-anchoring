"""Explicit inert input/output predicates for curated task families.

These predicates inspect Python values only. They never execute candidate source,
prove specification/reference correctness or authenticate a human review.
"""

from __future__ import annotations

import math
from typing import Any

DOMAIN_IDS = frozenset(
    {
        "integer_list_top_n_v1",
        "natural_cubes_difference_v1",
        "integer_divisible_by_11_v1",
        "next_palindrome_v1",
        "sorted_comparable_list_v1",
    }
)


def accepts_input(domain_id: str, args: Any) -> bool:
    """Reject unsupported families, incorrect arity and nonliteral value types."""
    if domain_id not in DOMAIN_IDS:
        raise ValueError("Unsupported executable domain predicate")
    if not isinstance(args, (list, tuple)):
        return False
    if domain_id == "integer_list_top_n_v1":
        if len(args) != 2:
            return False
        nums, n = args
        return (
            isinstance(nums, list)
            and all(type(v) is int for v in nums)
            and type(n) is int
            and 0 < n < len(nums)
        )
    if len(args) != 1:
        return False
    value = args[0]
    if domain_id == "natural_cubes_difference_v1":
        return type(value) is int and value >= 0
    if domain_id == "integer_divisible_by_11_v1":
        return type(value) is int
    if domain_id == "next_palindrome_v1":
        # Compare integers directly: do not stringify huge untrusted integers.
        return type(value) is int and 0 <= value < 10**100
    if type(value) is not list:
        return False
    return all(type(v) is str for v in value) or all(
        type(v) is int or (type(v) is float and math.isfinite(v)) for v in value
    )


def accepts_output(domain_id: str, value: Any) -> bool:
    """Require the declared result type; bool never substitutes for integer."""
    if domain_id not in DOMAIN_IDS:
        raise ValueError("Unsupported executable domain predicate")
    if domain_id == "integer_list_top_n_v1":
        return isinstance(value, list) and all(type(v) is int for v in value)
    if domain_id in {"integer_divisible_by_11_v1", "sorted_comparable_list_v1"}:
        return type(value) is bool
    return type(value) is int
