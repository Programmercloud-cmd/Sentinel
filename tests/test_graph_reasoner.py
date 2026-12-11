import unittest

from eye.model import GraphReasoner, supports_investigation


class GraphReasonerTests(unittest.TestCase):
    def test_round_trip(self):
        requests = []
        def reason(system, context):
            requests.append(context)
            if context["turn"] == 1:
                return {"turn": 1, "queries": [{"tool": "metric_readings"}], "report": None}
            return {"turn": 2, "queries": [], "report": {"summary": "Observed deviation"}}
        def respond(answer, turn):
            return [{"id": "E1", "result": 42}] if turn == 1 else None
        model = GraphReasoner("codex", reason)
        answer, provenance = model.investigate("Investigate", {}, {"alert": "A"}, respond)
        self.assertTrue(supports_investigation(model))
        self.assertEqual(answer["turn"], 2)
        self.assertEqual(requests[1]["previous_turns"][0]["evidence"][0]["id"], "E1")
        self.assertEqual(provenance["reasoning_provider"], "codex")

    def test_reject_wrong_turn(self):
        model = GraphReasoner("chat-completions", lambda *args: {"turn": 3})
        self.assertEqual(model.investigate("Investigate", {}, {}, lambda *args: None), ({}, {}))
        self.assertFalse(supports_investigation(None))
