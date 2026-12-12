"""Marketplace simulator-side search experiment readouts, never investigation rules."""
from collections import defaultdict
from datetime import timedelta
from statistics import median


def search_cohort(rows):
    group = defaultdict(list)
    for row in rows:
        if session := row["attrs"].get("session_id"):
            group[session].append(row)
    cohorts = {}
    for events in group.values():
        search = next((row for row in events if row["activity"] == "search_requested"
                       and isinstance(row["attrs"].get("response_ms"), (int, float))), None)
        if search is None:
            continue
        arm = search["attrs"].get("experiment_arm")
        version = search["attrs"].get("search_release")
        if arm not in {"rollout", "holdout"} or not version:
            continue
        cohort = cohorts.setdefault(arm, {"sessions": 0, "exposed": 0, "before_response": 0, "direct_orders": 0,
                                         "recommendation_orders": 0, "unclassified_orders": 0, "orders": 0,
                                         "payment_attempts": 0, "payment_successes": 0, "latencies": [],
                                         "releases": set(), "samples": []})
        cohort["sessions"] += 1
        cohort["releases"].add(version)
        response_ms = search["attrs"]["response_ms"]
        cohort["latencies"].append(response_ms)
        search_start = search["occurred_at"]
        responded = search_start + timedelta(milliseconds=response_ms)
        impressions = {row["id"]: row for row in events if row["activity"] == "feed_impression"
                       and search_start <= row["occurred_at"]}
        orders = {}
        for row in events:
            if row["activity"] == "order_confirmed" and row["occurred_at"] >= search_start:
                orders.setdefault(row["attrs"].get("order_id") or row["id"], row)
        first_order = min((row["occurred_at"] for row in orders.values()), default=None)
        eligible_impressions = [row for row in impressions.values()
                                if first_order is None or row["occurred_at"] < first_order]
        cohort["exposed"] += bool(eligible_impressions)
        cohort["before_response"] += any(row["occurred_at"] < responded for row in eligible_impressions)
        cohort["orders"] += len(orders)
        sample = [search]
        for order in orders.values():
            attrs = order["attrs"]
            linked = impressions.get(attrs.get("recommendation_impression_id"))
            if attrs.get("order_path") == "recommendation" and linked and linked["occurred_at"] < order["occurred_at"]:
                cohort["recommendation_orders"] += 1
                sample.extend((linked, order))
            elif attrs.get("order_path") == "direct":
                cohort["direct_orders"] += 1
                sample.append(order)
            else:
                cohort["unclassified_orders"] += 1
        attempts = {row["attrs"].get("payment_id") for row in events if row["activity"] == "payment_attempted"
                    and row["occurred_at"] >= search_start} - {None}
        successes = {row["attrs"].get("payment_id") for row in events if row["activity"] == "payment_succeeded"
                     and row["occurred_at"] >= search_start} - {None}
        cohort["payment_attempts"] += len(attempts)
        cohort["payment_successes"] += len(attempts & successes)
        if len(cohort["samples"]) < 4 and (orders or eligible_impressions):
            cohort["samples"].append(sample if orders else [search, eligible_impressions[0]])
    for cohort in cohorts.values():
        cohort["median_response_ms"] = median(cohort.pop("latencies"))
        cohort["releases"] = sorted(cohort["releases"])
    return cohorts
