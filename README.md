<p align="center"><img src="docs/images/sentinel-banner.svg" alt="Sentinel — Eye of the System" width="900"></p>

# Sentinel · Eye of the System

**An autonomous monitoring and investigation framework for instrumented businesses.**

Discover business processes from operational event data, detect deviations from historical behaviour, investigate anomalies using evidence, and track incidents through recovery. Sentinel's canonical investigation policy reasons over registered metrics and discovered relationships rather than a predefined shopping funnel.

Built at the Berlin Robotics & AI Hackathon 2026 for Almedia's Fully Agentic Monitoring challenge.

## What Sentinel does

- **Discover:** build a process graph from object-linked events with PM4Py and register business metrics against observed activities.
- **Detect:** evaluate scoped rolling measurements and time-aligned baselines; account for data maturity and sample size.
- **Investigate:** let the configured AI provider request bounded, read-only evidence and produce a cited diagnosis.
- **Track:** group alerts by measured relationships and follow recovery independently of model response time.
- **Evaluate:** generate synthetic fault experiments and assess reports against isolated, reproducible scenarios.

<p align="center"><img src="docs/images/architecture.svg" alt="Architecture: private simulation controls, observed events, process discovery, monitoring, agent evidence queries and independent review" width="900"></p>

<!-- verified-screenshots:start -->
## Application screenshots

Actual Chromium captures of seeded PostgreSQL smoke tests. The investigations use a deterministic test provider; independent AI review is not run in CI. ([CI run](https://github.com/Programmercloud-cmd/Sentinel/actions/runs/49023149278))

### Marketplace incident investigation

![Marketplace incident investigation](docs/images/screenshots/marketplace-dashboard.png)

### Support Tickets incident investigation

![Support Tickets incident investigation](docs/images/screenshots/support-dashboard.png)

### Benchmark dashboard showing measured smoke-test results

![Benchmark dashboard showing measured smoke-test results](docs/images/screenshots/benchmark-dashboard.png)

<!-- verified-screenshots:end -->

## Quick start

Python 3.12 is the original verified runtime. On Linux or macOS with Git installed:

```bash
git clone https://github.com/Programmercloud-cmd/Sentinel.git
cd Sentinel
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-local.txt
cp .env.example .env
python -m eye lab
```

Open the [Test Lab](http://127.0.0.1:8002/). Two local companies have separate publishers, databases and dashboards.

| Interface | URL |
|---|---|
| Marketplace Eye | http://127.0.0.1:8000 |
| Support Tickets Eye | http://127.0.0.1:8004 |
| Test Lab | http://127.0.0.1:8002 |
| Benchmark | http://127.0.0.1:8002/benchmark |

The generic policy is the active runtime path. The historical marketplace rules are not selected by an environment flag. The local statistical fallback works without an AI account; live agent investigations require a configured provider. The scenario planner and independent benchmark reviewer still require Devin credentials.

## Reasoning providers

Choose one in `.env`:

| Provider | Settings |
|---|---|
| Devin | `EYE_MODEL=devin`, `DEVIN_API_KEY`, `DEVIN_ORG_ID` |
| Codex CLI | `EYE_MODEL=codex` and an authenticated Codex CLI on PATH |
| Compatible JSON endpoint | `MODEL_NAME`, `MODEL_BASE_URL`, `MODEL_API_KEY`; leave `EYE_MODEL` unset |
| Statistical fallback | `EYE_MODEL=local` |

Devin, Codex and compatible JSON providers implement a shared bounded investigation contract: up to two batches of three reads, followed by a structured diagnosis. The local broker validates requested tools and evidence citations. Provider failure falls back to a statistical report. The alternative providers require live integration verification.

## Two independent businesses

| Marketplace | Support Tickets |
|---|---|
| Product and payment workflows | Ticket intake and resolution |
| Scoped checkout or payment failures | Queue-specific resolution regression |
| Country, platform and provider | Specialist or standard queue |
| Marketplace metric catalog | Registered intake and resolution metrics |

The Lab knows the intervention; Eye receives the resulting telemetry, not the scenario controls or expected diagnosis.

## Benchmark experiments

Open **Benchmark** from the Test Lab. A clean committed checkout and configured Devin service user are required.

- Leave the custom experiment blank to run the original ten-case marketplace suite.
- Choose Marketplace or Support Tickets and describe a custom experiment, such as a German mobile payment timeout or doubled ticket intake with specialist resolution falling to 30%.
- Devin proposes a validated, bounded simulation plan and rubric. The plan is recorded with the Git SHA and seed. Each case runs in an isolated database with one intervention hour and three recovery hours.
- An independent Devin review assesses report evidence, scope and observed breaks. The scoreboard tracks detection, false incidents and recovery.

Custom experiments are limited to supported simulator controls; arbitrary new fault mechanisms or arbitrary businesses require implementing a new simulator adapter. The current benchmark planner runs the generated validated plan without a separate preview approval.

## Technical documentation

- [Hackathon operational manual (historical snapshot)](https://github.com/Programmercloud-cmd/Sentinel/blob/a682b0839d5b566a07a09a8526afdc9ca4b8e1cb/README.md)
- [Original metric specification](https://github.com/Programmercloud-cmd/Sentinel/blob/365610a0bb23c9aa69e60c054be8063ed3bbfd22/docs/metrics.md)
- [Consolidation and historical archives](docs/consolidation.md)
- [Generic investigation implementation](eye/devin_investigation.py)
- [Benchmark plan contract](eye/benchmark_plan.py)

### Focused checks

```bash
python -m unittest discover -s tests -p test_graph_reasoner.py
python -m unittest discover -s tests -p test_benchmark_plan.py
python -m unittest discover -s tests -p test_devin_investigation.py
```

The old marketplace-specific investigation checks are available from the historical snapshot. Do not treat historical benchmark results as verified results for the consolidated engine.

For the PostgreSQL and browser smoke test, install Playwright, run `python -m playwright install chromium`, then run `EYE_MODEL=local python -m scripts.verify_sentinel`. This captures actual dashboard screenshots and stores measured results under `.runtime/screenshots/`. It uses a deterministic test provider, not a live AI service.

## Contributors and history

The hackathon produced multiple independent implementations. The canonical Sentinel runtime follows Programmercloud-cmd's late-hackathon generic Eye investigation architecture. Wang Yijun's independent agent and RaoufChaimaa's Shoply simulator are preserved in Git history, not incorporated into the canonical engine.

See [LICENSE](LICENSE).
