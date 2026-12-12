import unittest
from datetime import datetime, timedelta, timezone

from eye.lab_search import search_cohort


START = datetime(2026, 11, 21, 9, tzinfo=timezone.utc)


def event(identifier, activity, offset, *, ingest=None, **attrs):
    occurred = START + timedelta(seconds=offset)
    return {"id": identifier, "activity": activity, "occurred_at": occurred,
            "ingested_at": occurred if ingest is None else START + timedelta(seconds=ingest), "attrs": attrs}


class EvidenceBranchesTest(unittest.TestCase):
    def test_search_cohorts_check_session_order_and_impression_timing(self):
        rows = [
            event("search-a", "search_requested", 0, session_id="a", experiment_arm="holdout",
                  search_release="v1", response_ms=600),
            event("feed-a", "feed_impression", .3, session_id="a"),
            event("search-b", "search_requested", 0, session_id="b", experiment_arm="rollout",
                  search_release="v2", response_ms=100),
            event("order-a", "order_confirmed", 2, session_id="a", order_id="a",
                  order_path="recommendation", recommendation_impression_id="feed-a"),
            event("order-b", "order_confirmed", 2, session_id="b", order_id="b", order_path="direct"),
            event("order-mismatched", "order_confirmed", 2, session_id="b", order_id="other",
                  order_path="recommendation", recommendation_impression_id="feed-a"),
            event("feed-late", "feed_impression", 3, session_id="b"),
        ]
        cohorts = search_cohort(rows)
        self.assertEqual(cohorts["holdout"]["recommendation_orders"], 1)
        self.assertEqual(cohorts["holdout"]["before_response"], 1)
        self.assertEqual(cohorts["rollout"]["direct_orders"], 1)
        self.assertEqual(cohorts["rollout"]["unclassified_orders"], 1)
        self.assertEqual(cohorts["rollout"]["exposed"], 0)
