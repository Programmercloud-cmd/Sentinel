"""Investigate anomalous windows with the read-only observation tools."""

import json
import logging
from collections import deque
from datetime import datetime
from math import sqrt
from statistics import fmean

from psycopg.types.json import Jsonb

from eye.db import connect, state
from eye import devin_investigation, monitor
from eye.intervals import CADENCE, HOUR, aligned_history
from eye.model import supports_investigation
from eye.metric_policy import check_due, default_cadence
from eye.observation import observation_tool
from eye.seasonality import readings_at

log = logging.getLogger(__name__)
PRIORITY = {
    "measures": 0, "calculated_from": 1, "precedes": 2, "depends_on": 3,
    "part_of": 4, "associated_with": 5, "may_influence": 6, "sourced_from": 7,
}
def jsonb(value):
    return Jsonb(json.loads(json.dumps(value, default=str)))


def metric_node(metric_id):
    return f"metric:{metric_id}"


def save_report_snapshot(db, incident, phase, report, telemetry, cutoff):
    db.execute(
        """insert into report_snapshots (incident_id, phase, report, telemetry, observed_through)
           values (%s, %s, %s, %s, %s) on conflict (incident_id, phase) do update
           set report = excluded.report, telemetry = excluded.telemetry,
               observed_through = excluded.observed_through, written_at = excluded.written_at""",
        (incident, phase, jsonb(report), jsonb(telemetry), cutoff),
    )


def add_evidence(db, incident_id, start, kind, payload, node_id=None):
    return db.execute(
        """insert into evidence (incident_id, window_start, kind, node_id, payload)
           values (%s, %s, %s, %s, %s) returning id""",
        (incident_id, start, kind, node_id, jsonb(payload)),
    ).fetchone()["id"]


def reference(tool, metric_id, start, scope, baseline):
    dates = aligned_history(start, baseline)
    historic = tool("metric_readings", metric_id=metric_id, start=dates[-1],
                    end=dates[0] + CADENCE, scope=scope, aligned_to=start)
    periods = [row for row in historic if row["value"] is not None]
    if periods and all(row["details"].get("denominator") for row in periods):
        return (sum(row["details"]["numerator"] for row in periods) /
                sum(row["details"]["denominator"] for row in periods))
    return fmean(row["value"] for row in periods) if periods else None


def signal(tool, metric_id, start, scope, baseline):
    definition = tool("metric_definition", metric_id=metric_id)
    if not definition:
        return None
    scope = {key: value for key, value in scope.items() if key in definition["dimensions"]}
    readings = tool("metric_readings", metric_id=metric_id, start=start, end=start + CADENCE, scope=scope)
    if not readings or readings[-1]["value"] is None:
        return None
    observed = readings[-1]["value"]
    expected = reference(tool, metric_id, start, scope, baseline)
    return {
        "metric_id": metric_id, "name": definition["name"], "scope": scope,
        "observed": observed, "expected": expected, "sample_size": readings[-1]["sample_size"],
        "definition": definition["definition"],
    }


def collect_evidence(db, tool, anomaly, incident, baseline):
    start, scope = anomaly["window_start"], anomaly["scope"]
    as_of = anomaly.get("observed_at")
    root = metric_node(anomaly["metric_id"])
    if "id" in anomaly:
        add_evidence(db, incident, start, "anomaly", anomaly, root)
    breakdown = tool("metric_breakdown", metric_id=anomaly["metric_id"], window_start=start, as_of=as_of)
    comparisons = [row for row in breakdown if row["scope"].keys() == scope.keys()]
    comparisons = sorted(comparisons, key=lambda row: -row["sample_size"])[:12]
    add_evidence(db, incident, start, "segment comparison", comparisons, root)
    window_context = tool("company_context", window_start=start, as_of=as_of)
    add_evidence(db, incident, start, "window context", window_context)

    queue = deque([(root, 0, None)])
    seen, paths, signals, samples = {root}, [], [], []
    while queue and len(paths) < 8:
        node_id, depth, edge = queue.popleft()
        neighborhood = tool("graph_neighbors", node_id=node_id)
        node = neighborhood.get("node")
        if not node:
            continue
        paths.append(node_id)
        if edge:
            add_evidence(db, incident, start, "graph step", edge, node_id)
        if node["kind"] == "metric" and depth:
            reading = signal(tool, node["properties"]["metric_id"], start, scope, baseline)
            if reading:
                signals.append(reading)
                add_evidence(db, incident, start, "metric comparison", reading, node_id)
        if node["kind"] == "activity" and len(samples) < 8:
            rows = tool("supporting_events", window_start=start, scope=scope,
                        activities=[node["properties"]["activity"]], limit=3, as_of=as_of)
            if rows:
                samples.append({"node": node_id, "events": rows})
                add_evidence(db, incident, start, "observed events", rows, node_id)

        # Keep the fallback local; the agent selects additional evidence reads.
        if depth == 1:
            continue
        for link in sorted(neighborhood.get("edges", []), key=lambda row: (
            PRIORITY.get(row["kind"], 9), row["source"], row["target"]
        )):
            neighbor = link["target"] if link["source"] == node_id else link["source"]
            if neighbor not in seen and link["kind"] != "sourced_from":
                seen.add(neighbor)
                queue.append((neighbor, depth + 1, link))

    definition = tool("metric_definition", metric_id=anomaly["metric_id"])
    label = definition["name"]
    scope_label = ", ".join(f"{key} {value}" for key, value in sorted(scope.items())) or "whole business"
    observed, expected = anomaly["observed"], anomaly["expected"]
    is_rate = (definition["calculation"]["op"] in {"ratio", "share"}
               or definition["access"].get("unit") == "ratio")
    estimate = abs(expected - observed)
    if is_rate:
        size = anomaly["sample_size"]
        summary = f"{label} reached {observed:.1%} versus {expected:.1%} expected in {scope_label}."
        direction = "fewer" if observed < expected else "more"
        outcome = "outcomes"
        impact = f"About {round(estimate * size)} {direction} {outcome} versus baseline across {size} observations."
    else:
        summary = f"{label} reached {observed:.1f} versus {expected:.1f} expected in {scope_label}."
        impact = f"Observed volume differed from the baseline by about {estimate:.1f}."
    candidates = sorted(
        (row for row in signals if row["expected"] is not None and
         row["observed"] >= 4 and row["observed"] >= 3 * max(1, row["expected"])),
        key=lambda row: -(row["observed"] / max(1, row["expected"])),
    )
    likely = [
        f"{row['name']} increased to {row['observed']:.1f} compared with a baseline "
        f"of {row['expected']:.1f} ({metric_node(row['metric_id'])})."
        for row in candidates[:2]
    ] or ["The graph shows related activities, but this window does not isolate the failure mechanism."]
    report = {
        "summary": summary, "likely_causes": likely, "impact": impact,
        "uncertainty": "The observations establish the deviation and its scope. The underlying operational cause remains unverified.",
        "affected_scope": scope, "path": paths, "reasoning": "statistical",
    }
    context = {
        "anomaly": anomaly, "metric": label, "affected_scope": scope,
        "baseline_impact": impact, "metric_evidence": signals, "event_evidence": samples,
        "segment_comparison": comparisons, "context": window_context, "graph_path": paths,
    }
    if planned := readings_at(db, start, scope):
        context["planned_event"] = report["planned_event"] = planned
        add_evidence(db, incident, start, "planned event comparison", planned)
    return report, context


def finish_next_report(dsn, model, stop):
    with connect(dsn) as db:
        # A session lock permits one report worker per database, without holding a
        # transaction or an incident row lock during the provider request.
        if not db.execute("select pg_try_advisory_lock(hashtext('eye.pending_reports')) as claimed"
                          ).fetchone()["claimed"]:
            return False
        job = db.execute("select * from pending_reports order by incident_id limit 1").fetchone()
        db.commit()
        if not job or stop.is_set():
            return False
        context = job["context"]
        snapshot = context.pop("devin_investigation", None)
        report = job["fallback"]
        try:
            if snapshot and supports_investigation(model):
                def record(kind, payload):
                    # Keep every completed read visible while the provider considers it.
                    with db.transaction():
                        return f"E{add_evidence(db, job['incident_id'], snapshot['start'], kind, payload)}"

                diagnosis, evidence = devin_investigation.run(dsn, model, snapshot, record)
                context["devin_evidence"] = evidence
                record("investigation conclusion", {
                    "title": "Agent conclusion" if diagnosis else "Statistical fallback",
                    "observed_through": snapshot["cutoff"], **(diagnosis or report),
                })
                if diagnosis:
                    report = {**report, **diagnosis, "deep_investigation": "complete"}
        except Exception as exc:
            log.warning("Investigation provider failed (%s). Using the statistical report.", type(exc).__name__)
        if stop.is_set():
            return False
        if snapshot and report.get("investigation_method") not in {"devin_graph", "agent_graph"}:
            report = {**report, "deep_investigation": "complete"}
        db.execute("update incidents set report = report || %s where id = %s",
                   (jsonb(report), job["incident_id"]))
        cutoff = snapshot["cutoff"] if snapshot else (context.get("context", {}).get("window") or {}).get("observation_snapshot")
        save_report_snapshot(db, job["incident_id"], "initial", report, context, cutoff)
        db.execute("delete from pending_reports where incident_id = %s", (job["incident_id"],))
        return True


def watch_reports(dsn, stop, model, poll=0.5):
    while not stop.is_set():
        try:
            if finish_next_report(dsn, model, stop):
                continue
        except Exception:
            log.exception("Pending report could not be saved and will be retried")
            stop.wait(2)
        stop.wait(poll)


def open_incident(db, tool, start, baseline, anchor, alerts, model):
    incident_id = db.execute(
        """insert into incidents (metric_id, scope, opened_at, updated_at)
           values (%s, %s, %s, %s) returning id""",
        (anchor["metric_id"], jsonb(anchor["scope"]), start, start),
    ).fetchone()["id"]
    report, context = collect_evidence(db, tool, anchor, incident_id, baseline)
    agent_path = supports_investigation(model)
    if agent_path:
        def record(kind, payload):
            return f"E{add_evidence(db, incident_id, start, kind, payload)}"

        context["devin_investigation"] = devin_investigation.capture(db, tool, anchor, baseline, record)
        db.execute("insert into pending_reports values (%s, %s, %s)",
                   (incident_id, jsonb(context), jsonb(report)))
        report = {key: report[key] for key in
                  ("summary", "affected_scope", "path", "first_observable_break", "shared_explanation", "planned_event") if key in report}
    metric = tool("metric_definition", metric_id=anchor["metric_id"])
    report["measurement"] = {"observed": anchor["observed"], "expected": anchor["expected"],
                             "unit": metric["access"].get("unit", "count")}
    report["deep_investigation"] = "delegated" if agent_path else "complete"
    if anchor.get("observed_at"):
        report["observation_window"] = {key: anchor[key] for key in ("window_start", "window_end", "observed_at")}
    db.execute("update incidents set report = %s where id = %s", (jsonb(report), incident_id))
    if not agent_path:
        cutoff = (context["context"].get("window") or {}).get("observation_snapshot")
        save_report_snapshot(db, incident_id, "initial", report, context, cutoff)
    attach_alerts(db, incident_id, start, [row for row in alerts if row["id"] != anchor.get("id")],
                  "related anomaly")
    return incident_id


def contained_rate(first, second):
    """Estimate the rest-of-cohort rate after subtracting the nested cohort."""
    parent, child = sorted((first, second), key=lambda alert: len(alert["scope"]))
    if not parent["scope"].items() < child["scope"].items():
        return None
    total, scoped = parent["sample_size"], child["sample_size"]
    other = total - scoped
    if min(scoped, other) < 30:
        return None
    baseline = (parent["expected"] * total - child["expected"] * scoped) / other
    observed = (parent["observed"] * total - child["observed"] * scoped) / other
    if not (0 <= baseline <= 1 and 0 <= observed <= 1):
        return None
    variability = max(.025, 3 * sqrt(baseline * (1 - baseline) / other))
    deviation = (parent["observed"] - parent["expected"]) * total
    remainder = (observed - baseline) * other
    if abs(observed - baseline) <= variability and abs(remainder) <= .25 * abs(deviation):
        return {"reason": "The nested cohort explains most of the change. The remaining rate is near baseline.",
                "narrow_scope": child["scope"], "broad_scope": parent["scope"], "other_sample_size": other,
                "other_observed_rate": observed, "other_expected_rate": baseline,
                "broad_deviation": deviation, "unexplained_outcomes": remainder}
    return None


def matching_measurement(first, second, definitions):
    """Require scope support, compatible direction and measured inputs before joining two signals."""
    if (first["observed"] < first["expected"]) != (second["observed"] < second["expected"]):
        return None
    a, b = (definitions[row["metric_id"]]["calculation"] for row in (first, second))
    if first["scope"] != second["scope"]:
        if first["metric_id"] == second["metric_id"] and definitions[first["metric_id"]].get("op", a.get("op")) in {"ratio", "share"}:
            return contained_rate(first, second)
        return None
    if (a == b and abs(first["observed"] - second["observed"]) < .00001
            and abs(first["expected"] - second["expected"]) < .00001):
        return "Same scoped measurement and matching observed and expected values."
    if a.get("op") == "ratio" and b.get("op") == "count":
        first, second, a, b = second, first, b, a
    if (a.get("op") != "count" or b.get("op") != "ratio" or a["activity"] != b["activity"]
            or (a.get("where") or {}) != (b.get("where") or {})):
        return None
    reference = second.get("detection_reference") or {}
    attempts = second["sample_size"]
    available = reference.get("baseline_denominator")
    periods = reference.get("references")
    if attempts < 30 or not available or not periods:
        return None
    typical = available / periods
    current_numerator = second["observed"] * attempts
    if (abs(attempts - typical) <= max(typical * .10, 3 * typical ** .5)
            and abs(current_numerator - first["observed"]) < .01
            and abs(second["expected"] * typical - first["expected"]) < .01):
        return "Count matches the declared ratio numerator while eligible volume remains in its historical range."
    return None


def track_generic(db, start, alerts, model, history, current, observed_at):
    """Track registered measurements using declared semantics and observed cohorts."""
    incidents = db.execute("select * from incidents where recovered_at is null order by id").fetchall()
    if not incidents and not alerts:
        return
    definitions = {row["id"]: row for row in db.execute(
        f"select m.*, {monitor.DETECTION_OP} as op from metrics m").fetchall()}
    baseline = datetime.fromisoformat(state(db, "baseline_through"))
    tool = observation_tool(db)
    remaining = sorted(alerts, key=lambda row: (-row["score"], -len(row["scope"]), row["id"]))
    expected = sum(current.manifest.values()) if current else 0
    received = sum(current.received.values()) if current else 0
    good_data = current and current.covered and not current.missing_manifest and expected and received / expected >= .97

    def take_related(anchor, candidates):
        related = []
        for signal in candidates[:]:
            if why := matching_measurement(anchor, signal, definitions):
                candidates.remove(signal)
                related.append(dict(signal, relationship="shared measured inputs", grouping_evidence=why))
        return related

    for incident in incidents:
        metric, scope = incident["metric_id"], incident["scope"]
        definition = definitions[metric]
        if not check_due(definition, start):
            continue
        measurement = incident["report"].get("measurement")
        matching = [alert for alert in remaining if alert["metric_id"] == metric and alert["scope"] == scope
                    and start < incident["updated_at"] + HOUR
                    and (not measurement or (alert["observed"] < alert["expected"])
                         == (measurement["observed"] < measurement["expected"]))]
        if matching:
            for alert in matching:
                remaining.remove(alert)
            matching += take_related(matching[0], remaining)
            attach_alerts(db, incident["id"], start, matching, "ongoing anomaly")
        reading = db.execute("""select * from observations where metric_id=%s and window_start=%s and scope=%s""",
                             (metric, start, jsonb(scope))).fetchone()
        samples = monitor.baseline_readings(db, history, metric, scope)
        if not matching and (not good_data or not reading or reading["value"] is None or len(samples) < 3):
            continue
        cadence = definition["access"].get("cadence_minutes", default_cadence(definition))
        required = max(2, 60 // cadence)
        if matching:
            streak = 0
        else:
            level, _, size = monitor.baseline_level(samples, definition["op"])
            noise = monitor.score_noise(definition["op"], level, reading["sample_size"], size, samples)
            if noise is None:
                continue
            streak = incident["healthy_windows"] + 1 if abs(reading["value"] - level) < monitor.SCORE_THRESHOLD * noise else 0
            if streak:
                add_evidence(db, incident["id"], start, "recovery observation",
                             {**reading, "expected": level, "history_windows": len(samples)}, metric_node(metric))
        recovered = start if streak >= required else None
        payload = ({"recovery_observed_at": observed_at, "recovery": f"Returned to baseline in {required} scheduled checks."}
                   if recovered else {})
        db.execute("""update incidents set updated_at=%s, healthy_windows=%s, recovered_at=%s,
                      report=report || %s where id=%s""", (start, streak, recovered, jsonb(payload), incident["id"]))

    while remaining:
        anchor = remaining.pop(0)
        if good_data:
            narrower = next((row for row in sorted(remaining, key=lambda row: -len(row["scope"]))
                             if row["metric_id"] == anchor["metric_id"] and len(row["scope"]) > len(anchor["scope"])
                             and matching_measurement(anchor, row, definitions)), None)
            if narrower:
                remaining.remove(narrower)
                remaining.insert(0, anchor)
                anchor = narrower
        cohort = take_related(anchor, remaining) if good_data else []
        open_incident(db, tool, start, baseline, anchor, cohort, model)


def attach_alerts(db, incident_id, start, alerts, kind):
    for row in alerts:
        add_evidence(db, incident_id, start, kind, row, metric_node(row["metric_id"]))


