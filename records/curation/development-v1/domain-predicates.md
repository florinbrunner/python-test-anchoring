# Domain predicate preparation

This increment implements the already disclosed input domains for the four
reference-stage packets. It changes no retained source, packet, decision or frozen
selection rule. These are computational boundary checks, not approval of the
proposed domains, human reference verdicts or permission to execute a candidate.

| Packet | Predicate ID | Accepted inputs | Result type |
| --- | --- | --- | --- |
| [Mbpp/555](candidates/mbpp-555-reference-review.json) | `natural_cubes_difference_v1` | One exact integer greater than or equal to zero | Exact integer |
| [Mbpp/77](candidates/mbpp-77-reference-review.json) | `integer_divisible_by_11_v1` | One exact integer, including zero and negatives | Exact Boolean |
| [Mbpp/100](candidates/mbpp-100-reference-review.json) | `next_palindrome_v1` | One exact integer from zero through `10**100 - 1` | Exact integer |
| [Mbpp/567](candidates/mbpp-567-reference-review.json) | `sorted_comparable_list_v1` | One list of exact strings, or one list of exact integers and finite floats | Exact Boolean |

Booleans do not substitute for integers. Empty and singleton comparable lists are
valid inputs, as are unsorted lists and mixed finite int/float numeric lists.
Strings and numbers cannot mix; NaN and infinities are excluded. The predicate
checks the allowed input domain, not whether a list is sorted or a number is
divisible. Those are the function's scientific behavior, checked by its reference
and eventual tests. Comparing the palindrome integer directly avoids converting
an extremely large supplied integer to decimal text just to reject it.

The pure [domain functions](../../../src/test_anchoring/data/domains.py) inspect
values only and reject unsupported predicate IDs. `DataTask` uses the same registry
for input witnesses and requires witness output types appropriate to each family.
Exact Boolean/integer distinction prevents Python's `True == 1` equivalence from
silently accepting the wrong output type. The legacy Mbpp/4 list predicate and
integer-list output behavior are preserved. No existing candidate material digest
or human attestation is altered by registering a family.

A future final record must identify its predicate in the normal public domain
object and still satisfy the complete record schema, designated defect/witness,
provenance, exposure and two-human content-bound attestations. The four current
reference-stage JSON packets remain a different, inactive format; they cannot be
loaded as generation records. Registering a predicate does not make their domains
human-approved, validate source behavior, introduce a designated defect or allow a
model/run. Keep the reference-stage human gate before introducing defects.

Five inert regression methods check scalar arity/sign/digit bounds, exact types,
finite comparable-element lists, result-type refusal, all 438 retained input-domain
classifications and the still-closed human gate. The four retained Boolean inputs
are outside the proposed scalar domains, matching the packet's explicit disclosure;
434 cases satisfy the proposed predicates. Stored reference code is not invoked.
The schema tests use identical raising source strings as inert fixtures, never real
candidate defects or human attestations. Full scientific review and isolated
reference evidence remain separate obligations.

The author prepared these predicates and checks with Codex. T032 remains responsible
for its separately scoped verified-isolation reference-validation evidence; this
increment adds no execution or shared-infrastructure authority.
