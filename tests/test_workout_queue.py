import json
import unittest
from datetime import date
from garmin_sync.workout_queue import HEADERS, process, pending
from test_publish_workout import sample, FakeGarmin


class FakeSheet:
    def __init__(self):
        p = sample()
        self.rows = [HEADERS[:], ["example-id", p["date"], p["name"], json.dumps(p["steps"]), "PENDING", "", ""]]

    def request(self, method, suffix, body=None):
        if method == "GET":
            return {"values": [r[:] for r in self.rows]}
        self.rows[1][4:] = body["data"][0]["values"][0]
        return {}


class QueueTest(unittest.TestCase):
    today = date(2030, 1, 1)

    def test_dry_run_no_login(self):
        s = FakeSheet()
        process(s, lambda: self.fail("unexpected login"), self.today)
        self.assertEqual(s.rows[1][4], "PENDING")

    def test_apply_and_replay(self):
        s, api = FakeSheet(), FakeGarmin()
        self.assertEqual(process(s, lambda: api, self.today, apply=True), 1)
        self.assertEqual(s.rows[1][4], "SCHEDULED")
        self.assertEqual(s.rows[1][5], "123")
        self.assertEqual(process(s, lambda: self.fail("unexpected login"), self.today, apply=True), 0)

    def test_expired_not_sent(self):
        s = FakeSheet()
        self.assertEqual(pending(s.rows, date(2030, 1, 2)), [])

    def test_failed_verification_marks_review(self):
        s, api = FakeSheet(), FakeGarmin()
        api.get_scheduled_workouts_by_period = lambda *args: {"unrecognized": []}
        with self.assertRaises(ValueError):
            process(s, lambda: api, self.today, apply=True)
        self.assertEqual(s.rows[1][4], "REVIEW")
        self.assertEqual(api.schedules, 0)

    def test_failed_auth_leaves_pending(self):
        s = FakeSheet()
        def fail():
            raise RuntimeError()
        with self.assertRaises(RuntimeError):
            process(s, fail, self.today, apply=True)
        self.assertEqual(s.rows[1][4], "PENDING")
