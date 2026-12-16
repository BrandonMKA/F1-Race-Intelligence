# Championship intelligence (WP 6.3)

The Season Explorer has a separate Championship Lab view. It reuses the race summaries already fetched from the static snapshot, without further requests or new dependencies. Driver and constructor totals are independently derived from each archived race classification, and constructor points are attributed to the constructor recorded in that race. Missing rounds remain gaps in the historical chart. Invalid, missing or duplicate classification data blocks the lab rather than silently assuming zero points.

The scenario model is deterministic: starting archive points + additional rounds × assumed points per round. The controls allow 0–24 hypothetical rounds and 0–100 points per round in 0.5 increments. Assumptions are independent, may not correspond to a feasible joint race outcome, and are not official scoring rules. Equal points are shown as ties without countback. No actual calendar, sprint points, championship adjustments, title clinch logic or probabilities are implied. Driver codes and constructor names are assumed consistent within a season; names are not merged across aliases. A missing classification may affect all subsequent archive totals. Later unarchived rounds cannot be identified solely from the available archive.

Acceptance: run frontend Node tests, lint/build and browser review in dark/light, reduced motion and mobile; verify archive vs scenario labeling, driver/team selection, ties, missing rounds, tab navigation and no added data requests. No public data or deployment changes.

## Round playback and season comparison

Open a season and select Championship Lab, or use the season route with `?view=championship`. Play starts at the first archived round when the final frame is selected. The slider steps between recorded frames. Rows move with their competitor and the bar width is relative to the current highest total. Equal totals share a rank with alphabetical display order. A driver's accent uses the latest team recorded for that driver through the selected round. Colors are illustrative.

The points battle is A minus B after each archived round. Missing rounds and periods before either rival appears have no delta. The rival choices also drive the full historical progression and scenario controls. The hypothetical scenario always starts after the final archived round, regardless of playback position.

Use `?view=compare` to compare seasons. Each column shows the gap between the two largest cumulative point totals at the same round number. The shared scale uses the largest gap in either season with a minimum extent of one point. A tie gives zero. A frame with fewer than two entrants has no gap. Different leaders counts all distinct occupants of rank one, including co-leaders. The closest and last gaps use archived rounds only. Missing rounds are never interpolated. Neither view reconstructs official title results.
