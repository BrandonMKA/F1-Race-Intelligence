# Cutover preparation

The owner selected a Monaco 2026 replay-only exception, rights review, and preparation
without remote mutations. The exception is recorded but does not alter the existing
production audit. Do not use the private candidate as a production artifact.

Run `python -m pipeline.v2.cutover_prepare --apply --evidence .review/production-20261216T152628607901Z`.
Optional `--inspect-remote` performs the existing read-only inspection.
Review the website source counts, detailed partitions, derived model and assets, and
recovery archive groups. Archive group metadata is not complete provenance. Review
Jolpica, OpenF1, FastF1 and upstream data rights separately from software licenses;
review branding, artwork and model inputs. Record source terms, date, permitted
redistribution, attribution, and evidence hashes. Unresolved rights block uploads.

Existing Pages and durable weekly drafts remain unchanged and inactive remotely.
Before activation: implement and test the exact replay exception in production audit,
stage an authorized candidate, approve the dossier, verify hosted costs and provider
access, bootstrap and independently restore the seed. Verify three distinct remote
analytical generations before considering retention. Never delete a recovery asset
based on age alone. Verify hosted website and rollback before retiring legacy services;
export and independently restore Neon and verify all consumers first. No deletion,
publication, remote mutation, or legacy retirement command is supplied here.
