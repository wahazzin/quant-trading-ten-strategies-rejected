import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ops.ff_calendar_monitor as m  # noqa: E402

SAMPLE = [{"title": "CPI m/m", "country": "USD", "date": "2026-12-23T08:30:00-05:00", "impact": "High",
           "forecast": "0.3%", "previous": "0.2%"},
          {"title": "", "country": "USD", "date": "2026-12-23T08:30:00-05:00", "impact": "Low"}]


class R:
    def __init__(self, data): self.data = data
    def raise_for_status(self): pass
    def json(self): return self.data


class TestExportFallback(unittest.TestCase):
    def test_export_rows_have_log_schema_and_stable_ids(self):
        with mock.patch.object(m.requests, "get", return_value=R(SAMPLE)):
            a = m.fetch_export_events()
            b = m.fetch_export_events()
        self.assertEqual(len(a), 1)                              # empty title skipped
        e = a[0]
        self.assertEqual((e["date"], e["time"], e["currency"], e["impact"], e["source"], e["actual"]),
                         ("2026-12-23", "8:30am", "USD", "high", "export", ""))
        self.assertTrue(e["event_id"].startswith("x:"))
        self.assertEqual(a[0]["event_id"], b[0]["event_id"])    # same event -> same id -> upsert, no duplicate

    def test_no_order_or_broker_code(self):
        src = open(m.__file__).read()
        for bad in ("alpaca", "submit_order", "/v2/orders"):
            self.assertNotIn(bad, src.lower())


if __name__ == "__main__":
    unittest.main()
