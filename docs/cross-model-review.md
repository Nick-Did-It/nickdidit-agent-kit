# Cross-model review

Give a model that did not write the change the original request, the base and head, the diff, and the checks already run. Ask it to review read-only. Check that the diff contains only material you can share with the reviewer.

1. Run one full review. Ask for file and line, the behavior at risk, and a check or example that supports each finding. Focus on wrong results, broken existing use, data loss, exposure, and violations of the written scope.
2. Check each finding yourself. Make the smallest correction that preserves the intended behavior. Record why you set aside suggestions outside the scope.
3. If behavior changed or a finding remains open, ask for one targeted recheck covering those findings and the new diff. Ask the user before another round.
4. Record the exact head, checks, reviewer, open findings and release decision. A review of an older head covers the remaining changes only if you verified that the behavior under review stayed the same.

The [review-handoff mod](../mods/review-handoff/README.md) prepares a local bundle. Give the reviewer the actual base when it differs from the default branch.
