"""Exercise real PostgreSQL publishers, monitoring, evidence and browser rendering.

Run with: EYE_MODEL=local python -m scripts.verify_sentinel
The deterministic test provider exercises the shared query contract without cloud credentials.
No fabricated API responses or screenshots are used. Cloud-provider quality is not tested here.
"""
import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

import httpx
import uvicorn
from pgserver import get_server
from playwright.sync_api import sync_playwright

from eye import benchmark, benchmark_runner as runner
from eye.benchmark_plan import BenchmarkPlan
from eye.db import connect
from eye.lab import make_lab_app
from eye.model import GraphReasoner
from eye.web import make_app


def reason(_system, context):
    first = context["evidence"][0]
    if context["turn"] == 1:
        target = first["result"]["alert"]["metric_id"]
        return {"turn": 1, "queries": [{"tool": "metric_definition", "target": target,
                                         "reason": "Verify the measurement definition."}], "report": None}
    evidence = context["previous_turns"][-1]["evidence"][0]
    alert = first["result"]["alert"]
    ids = [first["id"], evidence["id"]]
    return {"turn": context["turn"], "queries": [], "report": {
        "summary": f"{alert['metric_id']} measured {alert['observed']:.3g} vs {alert['expected']:.3g} expected.",
        "likely_causes": ["Observed measurement deviation; operational mechanism remains unverified."],
        "impact": "Deviation from aligned baseline.",
        "uncertainty": "The deterministic test provider does not establish a root cause.",
        "evidence_ids": ids,
        "alternative": {"alternative": "Ordinary variation", "weakened_by": "The recorded alert crossed the statistical threshold.", "evidence_ids": ids},
        "stop_reason": "The contract smoke test completed its evidence read."}}


def serve(app, port, page, screenshot, path="/", selector=None):
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    server = uvicorn.Server(config)
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 40
        url = f"http://127.0.0.1:{port}"
        while time.monotonic() < deadline:
            try:
                if httpx.get(url + path, timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(.25)
        else:
            raise RuntimeError("Browser server did not start.")
        response = page.goto(url + path, wait_until="networkidle", timeout=60000)
        assert response and response.ok
        if selector:
            page.locator(selector).first.wait_for(state="visible", timeout=60000)
        page.wait_for_timeout(1500)
        page.screenshot(path=str(screenshot), full_page=True)
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def plans():
    common = {"traffic": 1, "benign": False}
    return [
        BenchmarkPlan.model_validate({**common, "name": "Scoped payment timeout", "business": "marketplace",
            "scenario": {"effect": "payment_timeout", "transition": "payment", "scope": {"country":"DE","platform":"mobile","provider":"Stripe"}, "severity":.85,"duration_hours":1},
            "support": None, "rubric":"Find the scoped payment performance decline."}),
        BenchmarkPlan.model_validate({**common, "name": "Support resolution regression", "business":"support",
            "scenario":None,"support":{"volume":1.65,"regression":True,"affected_queue":"specialist","resolution_probability":.15},
            "rubric":"Find the specialist resolution decline."}),
        BenchmarkPlan.model_validate({"name":"Healthy support surge","business":"support","scenario":None,
            "traffic":1,"support":{"volume":1.65,"regression":False,"affected_queue":None,"resolution_probability":.9},
            "benign":True,"rubric":"Do not treat higher intake as a resolution failure."}),
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(".runtime/screenshots"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    model = GraphReasoner("deterministic-test", reason)
    results = []
    sha = subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip()
    for index, plan in enumerate(plans()):
        print(f"Running {plan.name}", flush=True)
        with TemporaryDirectory(prefix="sentinel-verify-") as directory:
            server = get_server(Path(directory)/"data")
            try:
                # The synchronous MCP broker owns its asyncio.run() calls. Do not
                # enter Playwright's event loop until the database replay finishes.
                dsn = server.get_uri()
                runner.seed_template(dsn,42,plan.business)
                with patch("eye.benchmark_runner.configured_model", return_value=model):
                    result = runner.run_case(dsn,42,plan.case(),plan.business)
                result["id"] = f"{plan.business}-{index}"
                results.append(result)
                if plan.benign:
                    assert result["false_incidents"] == 0, "Healthy support surge raised an incident"
                    continue
                target = "payment_success_rate" if plan.business == "marketplace" else "support_ticket_resolution_rate"
                reports = [r for r in result["reports"] if r["report"].get("investigation_method") == "agent_graph"]
                with connect(dsn) as db:
                    incidents = db.execute("select * from incidents where metric_id=%s order by id",(target,)).fetchall()
                assert incidents, f"No {target} incident"
                assert reports, "No validated agent evidence report"
                assert result["pending_reports"] == 0, "Pending reports remain"
                focus = next((i for i in incidents if i["report"].get("investigation_method")=="agent_graph"),None)
                assert focus, "Target incident did not finish its investigation"
                assert focus["recovered_at"] is not None, "Target incident did not recover"
                app = make_app(dsn, model)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(headless=True)
                    page = browser.new_page(viewport={"width":1600,"height":1000}, device_scale_factor=1)
                    serve(app,18100+index,page,args.output/f"{plan.business}-dashboard.png",
                          path=f"/?incident={focus['id']}",selector=".incident-card")
                    browser.close()
            finally:
                server.cleanup()
    # Display the measured smoke run in the actual benchmark UI, with no AI score.
    with TemporaryDirectory(prefix="sentinel-benchmark-screen-") as directory:
        started = datetime.now(timezone.utc).isoformat()
        identifier = uuid4().hex
        run = {"id":identifier,"sha":sha,"version":"2","seed":42,
               "models":{"eye_provider":"deterministic-test","eye_model":None,"reviewer":"not run","devin_mode":"not configured"},
               "description":"CI verification: measured cases, deterministic test provider, not independently scored",
               "business":"marketplace and support","investigation_policy":"generic",
               "started_at":started,"finished_at":started,"status":"unscored",
               "case_count":len(results),"cases":results}
        with patch.object(benchmark, "RESULTS", Path(directory)):
            benchmark.write_run(Path(directory)/(identifier+".json"), run)
            app = make_lab_app()
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width":1600,"height":1000}, device_scale_factor=1)
                serve(app,18105,page,args.output/"benchmark-dashboard.png",
                      path=f"/benchmark?run={identifier}",selector="#benchmark-results")
                browser.close()
    # Save the real smoke-run results, separate from normal scored runs.
    (args.output/"verification.json").write_text(json.dumps({"sha":sha,"provider":"deterministic-test","cases":results},default=str,indent=2))
    print("Both business regressions, recovery and benign support surge verified.",flush=True)


if __name__ == "__main__":
    main()
