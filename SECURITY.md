# Security and safe research execution

Keep this course repository private. Report accidental secrets or unsafe execution
privately to the repository owner; do not paste credentials into an Issue. Rotate an
exposed credential promptly and review history. The hygiene scanner catches common
patterns only and is not proof that every secret was detected.

Generated code and external issue/log content are untrusted data. Never execute
model suites in a credential-bearing environment. Follow the infrastructure plan.
No self-hosted GitHub runner, paid inference fallback, hosted service or background
worker is installed by setup. Protect all infrastructure changes with human review.
