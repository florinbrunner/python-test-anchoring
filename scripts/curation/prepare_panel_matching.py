"""Search a frozen per-task donor inventory with the existing T009 preparation."""

from collections.abc import Mapping
from itertools import permutations
from typing import Any, TypedDict

from src.test_anchoring.inference.manifest import SEEDS, Tokenizer, digest, public_bundle, sha_text, text
from src.test_anchoring.inference.secondary import _preparation

# T009 uses these ValueErrors for feasibility failures. Other preparation errors
# and errors from the tokenizer itself must abort rather than exclude a donor.
MATCH_FAILURES = {
    "exact block/rendered token matching failed: B1/U1",
    "exact block/rendered token matching failed: B1/N1",
    "exact block/rendered token matching failed: B2-context/U2",
    "exact block/rendered token matching failed: B2-context/N2",
    "rendered prompt exceeds 4096 input + 4096 output; never truncate",
}


class Assignment(TypedDict):
    unrelated: tuple[str, str]
    neutral: tuple[str, str]


class Rejection(TypedDict):
    assignment: Assignment
    failures: dict[int, str]


class MatchResult(TypedDict):
    task_id: str
    public_sha256: str
    category_index: int
    category_rank: int
    relevant_sha256: tuple[str, str]
    inventory_sha256: dict[str, dict[str, str]]
    assignment: Assignment | None
    requests: list[dict[str, Any]]
    rejected: list[Rejection]


class _CheckedTokenizer:
    """Distinguish a tokenizer exception from T009's own feasibility errors."""

    def __init__(self, tokenizer: Tokenizer) -> None:
        self.tokenizer = tokenizer

    def render(self, messages: list[dict[str, str]]) -> str:
        try:
            return self.tokenizer.render(messages)
        except ValueError as error:
            raise RuntimeError("panel tokenizer render failed") from error

    def encode(self, rendered: str) -> list[int]:
        try:
            return self.tokenizer.encode(rendered)
        except ValueError as error:
            raise RuntimeError("panel tokenizer encode failed") from error


def match_task(
    *,
    public: dict[str, Any],
    b1: str,
    b2: str,
    unrelated: Mapping[str, str],
    neutral: Mapping[str, str],
    category_index: int,
    category_rank: int,
    tokenizer: Tokenizer,
) -> MatchResult:
    """Find the first assignment valid at all three seeds, or return exhaustion.

    The caller supplies the immutable, eligible inventory for this target, with
    unique IDs and complete as-reviewed bodies. Semantic review and roster
    selection stay upstream. A missing assignment means the search exhausted
    the distinct ordered pairs, including when a pool has fewer than two IDs.
    No inventory IDs or audit records are sent to the tokenizer.
    """
    preparation = _preparation()
    public = public_bundle(public, "A", "evaluation")
    preparation.block_order(category_index, category_rank, SEEDS[0])
    if b1 == b2:
        raise ValueError("two distinct alternative implementations required")

    unrelated, neutral = dict(unrelated), dict(neutral)
    for candidate in (*unrelated, *neutral):
        text(candidate)
    for body in (b1, b2, *unrelated.values(), *neutral.values()):
        text(body)
        if preparation.MARKER in body or "<<<END CONTEXT BLOCK " in body:
            raise ValueError("reserved context delimiter in body")
    if unrelated.keys() & neutral.keys():
        raise ValueError("donor candidate IDs must be unique")

    u_ids, n_ids = sorted(unrelated), sorted(neutral)
    result: MatchResult = {
        "task_id": public["task_id"],
        "public_sha256": digest(public),
        "category_index": category_index,
        "category_rank": category_rank,
        "relevant_sha256": (sha_text(b1), sha_text(b2)),
        "inventory_sha256": {
            "unrelated": {key: sha_text(unrelated[key]) for key in u_ids},
            "neutral": {key: sha_text(neutral[key]) for key in n_ids},
        },
        "assignment": None,
        "requests": [],
        "rejected": [],
    }
    checked_tokenizer = _CheckedTokenizer(tokenizer)
    # A pair is ordered by canonical slot; either orientation can be feasible.
    for u_pair in permutations(u_ids, 2):
        u1, u2 = (unrelated[key] for key in u_pair)
        for n_pair in permutations(n_ids, 2):
            n1, n2 = (neutral[key] for key in n_pair)
            assignment: Assignment = {"unrelated": u_pair, "neutral": n_pair}
            contexts = {
                "B1": [b1],
                "B2-context": [b1, b2],
                "U1": [u1],
                "U2": [u1, u2],
                "N1": [n1],
                "N2": [n1, n2],
            }
            requests: list[dict[str, Any]] = []
            failures: dict[int, str] = {}
            for seed in SEEDS:
                try:
                    requests.extend(
                        preparation.prepare_task(
                            public=public,
                            contexts=contexts,
                            purpose="evaluation",
                            category_index=category_index,
                            category_rank=category_rank,
                            seed=seed,
                            tokenizer=checked_tokenizer,
                        )
                    )
                except ValueError as error:
                    if str(error) not in MATCH_FAILURES:
                        raise
                    failures[seed] = str(error)
            if not failures:
                result["assignment"] = assignment
                result["requests"] = requests
                return result
            result["rejected"].append({"assignment": assignment, "failures": failures})
    return result
