import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from pgserver import get_server
from psycopg.types.json import Jsonb
from eye import investigation
from eye.db import connect, setup
from eye.model import GraphReasoner


class PendingReportTest(unittest.TestCase):
    def test_generic_report_preserves_concurrent_recovery(self):
        with TemporaryDirectory() as directory:
            server = get_server(Path(directory) / "data")
            try:
                dsn = server.get_uri()
                start = datetime(2026, 11, 21, tzinfo=timezone.utc)
                with connect(dsn) as db:
                    setup(db)
                    db.execute("insert into metrics (id,name,definition,calculation) values ('success','Success','Outcome rate','{}')")
                    incident = db.execute("insert into incidents (metric_id,scope,opened_at,updated_at) values ('success','{}',%s,%s) returning id", (start,start)).fetchone()["id"]
                    db.execute("insert into pending_reports values (%s,%s,%s)", (incident, Jsonb({"devin_investigation":{"start":start.isoformat(),"cutoff":start.isoformat()}}), Jsonb({"summary":"Fallback","reasoning":"statistical"})))
                entered, release, stop = Event(), Event(), Event()
                def investigate(*args):
                    entered.set()
                    if not release.wait(10):
                        raise TimeoutError("Test not released")
                    return {"summary":"Agent report","reasoning":"model","investigation_method":"agent_graph"}, []
                with patch("eye.investigation.devin_investigation.run", side_effect=investigate):
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        pending = pool.submit(investigation.finish_next_report,dsn,GraphReasoner("test",lambda *_: {}),stop)
                        try:
                            self.assertTrue(entered.wait(5))
                            with connect(dsn) as db:
                                db.execute("update incidents set recovered_at=%s,report=%s where id=%s", (start,Jsonb({"recovery":"Recovered"}),incident))
                        finally:
                            release.set()
                        self.assertTrue(pending.result(timeout=10))
                with connect(dsn) as db:
                    row = db.execute("select * from incidents where id=%s",(incident,)).fetchone()
                    self.assertEqual(row["recovered_at"],start)
                    self.assertEqual(row["report"]["recovery"],"Recovered")
                    self.assertEqual(row["report"]["summary"],"Agent report")
                    self.assertIsNone(db.execute("select 1 from pending_reports").fetchone())
            finally:
                server.cleanup()
