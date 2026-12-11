# Sentinel · Judges’ demo

Sentinel now showcases the company-agnostic investigation policy developed at the end of the hackathon. The original demonstration script is preserved in [the hackathon snapshot](https://github.com/Programmercloud-cmd/Sentinel/blob/a682b0839d5b566a07a09a8526afdc9ca4b8e1cb/DEMO.md).

1. Follow the [quick start](README.md) and open the Test Lab at http://127.0.0.1:8002.
2. Select Marketplace, preview a scoped payment timeout and apply the scenario. Open its Eye dashboard and inspect the evidence and graph.
3. Switch to Support Tickets. Compare a healthy intake surge with a specialist resolution regression. The same monitoring policy uses the registered metric and observed cohorts.
4. Open Benchmark, choose a business and enter a custom experiment. Inspect the saved scenario plan, scoped alert, recovery and independent evaluation. The planner and reviewer require Devin credentials.
5. Explain the separation: the simulated business and reviewer know the scenario; the investigation engine sees only telemetry. The historical benchmark numbers belong to the hackathon snapshot, not the current engine.

The CI smoke verification uses a deterministic test provider and real PostgreSQL publishers. Run `python -m scripts.verify_sentinel` after installing Playwright and Chromium. It captures the actual interfaces and measured case results, not a live-provider quality evaluation.
