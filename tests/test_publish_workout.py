import copy
import unittest
from garmin_sync.publish_workout import build, publish, verify, METERS_PER_MILE


def sample():
    return {"name": "Example interval workout", "date": "2030-01-01", "steps": [
        {"kind": "warmup", "miles": 1, "fast": "10:00", "slow": "11:00"},
        {"kind": "interval", "miles": 0.75, "fast": "8:00", "slow": "8:30"},
        {"kind": "recovery", "miles": 0.5, "fast": "10:30", "slow": "11:30"},
        {"kind": "cooldown", "miles": 1, "fast": "10:00", "slow": "11:00"}]}


class FakeGarmin:
    def __init__(self):
        self.workout = None
        self.calendar = []
        self.uploads = 0
        self.schedules = 0

    def get_workouts(self, **kwargs):
        return [self.workout] if self.workout else []

    def upload_workout(self, payload):
        self.uploads += 1
        self.workout = dict(copy.deepcopy(payload), workoutId=123)
        return self.workout

    def get_workout_by_id(self, identifier):
        return self.workout

    def get_scheduled_workouts_by_period(self, start, end):
        return [entry for entry in self.calendar if entry["date"] == start]

    def schedule_workout(self, identifier, day):
        self.schedules += 1
        self.calendar.append({"workoutId": identifier, "date": day})


class PublishTest(unittest.TestCase):
    def test_distance_and_pace(self):
        payload, day = build(sample())
        steps = payload["workoutSegments"][0]["workoutSteps"]
        self.assertAlmostEqual(sum(s["endConditionValue"] for s in steps), 3.25 * METERS_PER_MILE)
        self.assertAlmostEqual(steps[1]["targetValueOne"], METERS_PER_MILE / 510)
        self.assertAlmostEqual(steps[1]["targetValueTwo"], METERS_PER_MILE / 480)
        self.assertEqual(day, "2030-01-01")

    def test_idempotent_publish(self):
        payload, day = build(sample())
        api = FakeGarmin()
        self.assertEqual(publish(api, payload, day), 123)
        self.assertEqual(publish(api, payload, day), 123)
        self.assertEqual((api.uploads, api.schedules), (1, 1))

    def test_conflicting_name(self):
        payload, day = build(sample())
        api = FakeGarmin()
        api.upload_workout(payload)
        payload["workoutSegments"][0]["workoutSteps"][0]["endConditionValue"] = 100
        with self.assertRaises(ValueError):
            publish(api, payload, day)
        self.assertEqual(api.schedules, 0)

    def test_invalid_range(self):
        plan = sample()
        plan["steps"][1]["fast"] = "9:00"
        with self.assertRaises(ValueError):
            build(plan)

    def test_unrecognized_calendar_fails(self):
        payload, day = build(sample())
        api = FakeGarmin()
        api.get_scheduled_workouts_by_period = lambda *args: {"unexpected": []}
        with self.assertRaises(ValueError):
            publish(api, payload, day)
        self.assertEqual(api.schedules, 0)
