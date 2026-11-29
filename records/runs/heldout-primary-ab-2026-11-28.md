# Held-out Llama A/B generation reconciliation

T014 records the completed owner-authorized primary-first A/B generation on
November 28, 2026. The seven original PACE allocations, 7386269 through
7386275, returned 594 requests. Separately authorized job 7403847 returned
the six prospectively repaired Mbpp/56 v2 requests, filling the previously
unattempted slots for A and B at seeds 11, 22, and 33. The fixed total is
600 requests across 100 held-out tasks.

- [Original released assessment](../reproduction/released-prospective-assessment/original-20261128.md)
- [Original independent attribution](../reproduction/released-prospective-attribution/original-20261128.md)
- [Separate Mbpp/56 v2 assessment](../reproduction/mbpp-56-successor-assessment/november-28-2026.md)
- Original canonical 1,200-cell manifest SHA-256
  `d65a93b84bbd0a791c8df4c2a34b9abc5f097e72e02de04fca4900bb181914be`.
- Separate A/B successor manifest SHA-256
  `f03eb5116bd6467acbe79a77e916e2b0828a728c7e623524e6460ad362e18bbf`.
- Retained joined campaign SHA-256
  `1d0db49fb4fa0d27e94f9c95df6dbdb91a3edcd4e8c9cdb6d8f246db4857f1b3`.
- Registered primary replay result SHA-256
  `90980ebf38cfc41efa9ea2900798bf2b7c22601be84b241246f786cf4b0b1c64`.

The seven original allocations used 6,499 elapsed A100-seconds. The
separate successor approval retained 32,400 GPU-seconds and allowed a
further 3,600, for an inclusive reservation ceiling of 36,000
GPU-seconds. The serial allocation, scope, and release receipts remain in
private custody alongside the verified per-allocation records.

The registered estimate and full original/successor lineage are preserved.
C/D remains separately governed by T078, with 600 intended slots and
its own release, runtime, fresh accounting, and allocation checks.
This record reconciles completed A/B generation and existing evidence.
