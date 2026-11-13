# Local human review app

The app presents nine development specification/reference packets and the separate
Mbpp/429 oracle decision. It reads committed source as text, guides a human through
inspection and saves their own decisions locally. It never executes a candidate,
reference or generated suite, uploads reviews, or edits scientific source records.

## Start and resume

On this Mac, double-click [start.command](../../scripts/human_review/start.command)
or run the following from the repository root with Python 3.11 or newer:

```sh
python3 -m scripts.human_review --open
```

The server binds only to `127.0.0.1`, normally on port 8765. Keep its Terminal window
open while reviewing; Control-C stops it. Restarting resumes saved drafts and
records. Use `--port 8766` if another application occupies the default port.
`--data-dir /absolute/path` selects a different private local workspace. The default
workspace is `.agent-state/human-reviews`, outside Git. No extra packages or remote
assets are required. The project development environment is used when available by
the Mac launcher.

## Review flow

1. Choose your own name and open a packet from your queue. The team view shows the
   allocation of work, not other people's verdicts or explanations.
2. Read the public specification and proposed domain first. Privately write your
   own interpretation, initial judgment and uncertainty before opening reference
   code, evaluator cases, raw proposals or AI reasoning. Preserve those initial notes in your
   existing rationale, and disclose any earlier exposure. This is an inspection
   order, not another approval stage.
3. Then trace the reference and inspect selected original cases and separate
   controls before optionally revealing AI-prepared reasoning. The app's navigation
   prompts are also AI-prepared assistance. Original values, runtime
   encodings, expected values and types are displayed as exact strings; browser
   number conversion cannot round large integers. Upstream-only cases stay distinct.
4. Inspect the retained execution evidence and its limitations. Batch summaries
   describe finite isolated checks, not human validation. Mbpp/429 has no execution
   evidence and requests an oracle-only judgment.
5. Mark only materials and cases actually inspected. Opening a file and declaring
   that you inspected it are separate events. Enter your own verdicts and rationale,
   prior exposure and assistance, then affirm and save the review record. Approval
   is never preselected. Reject and unresolved are valid outcomes.

Keep each reviewer's rationale and verdict private until both assigned humans have
submitted their independent records. On separate computers, use personal workspaces
and export each person's own records for the lead. On a shared computer, select only
your own identity; the lead withholds the other person's export until both submit.
An immutable submission locks that individual's attestation. The app does not
authenticate identity, prevent another identity from being selected, enforce the
public-first viewing order or provide a paired-review reveal lock. Record actual
exposure and chronology; never infer blinding from navigation or a timestamp.

The nine reference packets have six assigned reviews per person. The existing seven
pairs remain as agreed: Florin/Aarnav for 555 and 100; Florin/Christopher for 77 and
308; Aarnav/Christopher for 567, 57 and 226. New pairings are explicitly proposed:
Florin/Aarnav for 554 and Florin/Christopher for 11. Florin's separate 429 oracle
review is additional. These assignments do not transfer T011 candidate custody.

## Shared preparation and batching

Florin retained two independent human semantic reviews for all 120 tasks on November
13. Simplification concerns preparation and mechanical duplication; the separate
two-human assertion audit and every scientific eligibility gate remain unchanged.

For each material version, prepare one committed, digest-bound packet and a single
set of technical evidence for both reviewers. Reuse its source/material hashes,
preparation plan, isolated execution receipts, command/environment/profile records
and retained output links. The lead links the matching complete evidence from the
existing [validation records](curation-validation.md) in the batch's existing
Issue/PR. The app displays a bound batch summary, not all raw request or isolation
evidence; follow those existing records when inspecting the technical claim.
For the current reference batches, the complete accounts and retained evidence
links are under [four reference packets](curation-validation.md#four-development-reference-packets),
[three-reference subset](curation-validation.md#three-reference-subset-isolated-validation-t036)
and [completed third batch](curation-validation.md#third-batch-completed-isolated-reference-validation).
Neither reviewer needs a duplicate mechanical run merely because two humans review
the material. Disputed evidence or changed execution inputs require reconciliation
and appropriate reruns in verified isolation under existing task and execution
authority, preserving every earlier attempt.

Both humans still independently judge the specification, domain, reference and,
at the appropriate existing stage, designated defect and witness. Shared execution
evidence supplies neither human verdict. These nine app packets are specification/
reference reviews; the separate 429 packet is oracle-only. Neither approves defects
or witnesses, and this catalog is not an all-120 review queue. Continue later stages
through the existing T011 records/Issue workflow and required reviews before defect
preparation. Preserve original sources, exposure history and completed reviews;
changed material requires the existing version-bound re-review rather than reuse of
an old approval for different bytes.

Batch packet preparation and reviewer assignments within the existing lanes and
selection/exposure order. Use the agreed pairs above; keep the two explicitly
proposed pairings labelled as proposed. Reviewers can work independently on the same
prepared batch. T011 retains candidate custody, and the development exposure boundary
still precedes held-out inspection. No new service, packet system or approval stage
is needed for this procedural reuse.

Record self-reported active review minutes and correction minutes separately in the
existing rationale or batch Issue/PR, excluding idle time and noting prior exposure.
The app's save/submission timestamps are not an active-time measurement. Measure
actual review and correction effort across representative packets before forecasting
savings; the required number of independent human semantic judgments is unchanged.

## Evidence, identity and reconciliation

Each server start pins one committed Git revision. Material is read from that exact
revision, so uncommitted file changes never enter a packet. Proposal/upstream hashes
must match their prepared plan; the 429 oracle builder must also match its bound
driver hash. Every displayed packet has a content hash covering materials and guide
content. Unchanged material can retain its hash across unrelated commits; changed
material makes an old draft or submission stale. Each saved record also identifies
its actual source commit and material hashes.

Selecting a reviewer name is self-identification, not authentication or independent
proof of authorship. A person with access to this computer and private workspace can
access its files. The interface serves only the selected reviewer's detailed records;
the workload view exposes counts without other people's scientific answers. For
reviews on separate computers, each person uses their own local checkout/workspace
and exports their own records. This version has no shared remote synchronization.

Drafts can change. Submitted records are immutable local attestations; a revision
creates a new record. A repeated identical submission ID returns the original
record, while different contents with the same ID are rejected. The app validates
required fields and content bindings, not the quality or truth of a human's reasoning.

Export your records from the app for the lead to reconcile. Records remain
**human-entered, pending lead verification**. The lead must verify actual authorship,
review scope, rationale, exposure and exact materials before applying evidence to
the existing scientific records. The app does not automatically populate
`human_reference_reviews`, approve a domain/defect, satisfy the two-distinct-human
requirement, authorize execution or complete T011. Original supplied files and
historical evidence remain unchanged.

## Local verification and boundaries

The HTTP interface uses a per-process write token, checks Host/Origin, bounds JSON
bodies and form fields, and serves only known routes and material IDs. A workspace
lock prevents two app processes from writing the same directory simultaneously.
Writes replace the state atomically; submitted records append as new objects and
no API edits an earlier record. Symlinked storage entries are refused. Save failures remain visible and must not be treated as saved.

The regression suite checks exact source/case preservation, large integers and
Boolean types, material binding, persistence, idempotency, stale content, independent
review visibility and HTTP request boundaries. Browser verification covers the actual
guided flow, draft resume and explicit submission. These are engineering checks;
they supply no human scientific verdict.
