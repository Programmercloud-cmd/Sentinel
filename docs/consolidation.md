# Consolidation and history

The target is one canonical generic investigation architecture. The original November 22 hackathon snapshot is commit `a682b0839d5b566a07a09a8526afdc9ca4b8e1cb`. The first generic implementation is `1923625732583a82fdbb498912ab9aa450baf812`.

## Historical references

- Original marketplace pipeline: `jacob/v1` at `66c414f29a283699e87ce3df8bf11b22b34160db`.
- Wang Yijun's final agent: `UI/Agent` at `ab63bf71c9d4810f345b076775224c68cfd7bca6`.
- RaoufChaimaa's full-year simulator: `chaimaa-full-year` at `2c16339bfb6b8f5ab72ce555526e89abf905a768`.
- Metric specification: `plan/jacob` at `365610a0bb23c9aa69e60c054be8063ed3bbfd22`.

A scoped GitHub Actions publication job runs only after successful verification on main and while the consolidation branch exists. It commits real screenshots only. Historical branches are intentionally retained until the owner completes testing and explicitly approves archival and deletion. The guarded `python -m scripts.archive_branches` utility prints the exact archive tags and deletions; use `--apply` only after the consolidation is merged, reviewed and tested. It verifies remote tags and uses exact branch leases before atomic deletion. Keep refs until this succeeds. Do not merge the independent agent or simulator.

## Release gate

The consolidation is the canonical version on main; keep the historical branches available while testing continues. Run the focused unit tests and PostgreSQL/browser smoke verification. Independently validate live provider quality when credentials are available. The CI smoke tests use a deterministic test provider. The active runtime selects the generic policy only. The old marketplace investigation functions, specialized grouping modules and dependent historical regression commands have been removed from the consolidation branch; simulator-side marketplace metrics and experiment readouts remain.

Historical reports and recordings are evidence of the original project, not verification of the new changes.
