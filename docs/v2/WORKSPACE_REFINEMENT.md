# Package F.2 — Workspace refinement

Centralized race workspace resolution preserves valid and legacy strategy links, explains blocked recording requests and classification-only timing requests, and avoids requesting hidden recordings. Historical analysis-only pages expose the existing delivery reason. Race loading now offers an explicit retry with abort protection and attempt-bound state; loading text identifies the operation. Narrow workspace controls retain a 44px minimum height.

Qualification: run frontend unit tests, lint, build and static browser qualification. Manually test failed race fetch then retry, switching race during loading, old-season replay links, classification-only pace/strategy links, and narrow layouts in both themes. No generated data or publication changes.
