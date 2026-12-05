import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from backend import bingo_generation_limits as limits


class FakeResult:

    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConnection:

    def __init__(self, now, events):
        self.now = now
        self.events = events

    def execute(self, sql, params=None):

        if "clock_timestamp()" in sql:
            return FakeResult([{"now": self.now}])

        if "SELECT generated_at" in sql:

            guild, collection, user, cutoff, end = params

            return FakeResult([
                {"generated_at": event}
                for event in sorted(
                    self.events.get(
                        (guild, collection, user),
                        []
                    )
                )
                if cutoff <= event <= end
            ])

        raise AssertionError("Unexpected SQL: " + sql)


class GenerationLimitTests(unittest.TestCase):

    def setUp(self):

        self.anchor = datetime(
            2026, 12, 5, 12, 0,
            tzinfo=timezone.utc
        )

        self.settings = {
            **limits.DEFAULT_GENERATION_SETTINGS,
            "enabled": True,
            "enabled_since": self.anchor
        }

        self.events = {}

        self.conn = FakeConnection(
            self.anchor,
            self.events
        )

        self.patcher = patch.object(
            limits,
            "get_settings",
            side_effect=lambda *args: self.settings.copy()
        )

        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def allowance(self, user="member1", collection="collection1"):

        return limits.get_allowance(
            self.conn,
            "guild1",
            collection,
            user
        )

    def add_event(self, hours=0, user="member1",
                  collection="collection1"):

        self.events.setdefault(
            ("guild1", collection, user),
            []
        ).append(
            self.anchor + timedelta(hours=hours)
        )

    def test_disabled_is_unlimited(self):

        self.settings["enabled"] = False

        self.assertTrue(self.allowance()["can_generate"])
        self.assertIsNone(self.allowance()["remaining"])

    def test_new_member_has_three_generations(self):

        self.assertEqual(
            self.allowance()["remaining"], 3
        )

    def test_first_card_free(self):

        counted = limits.check_generation(
            self.conn,
            "guild1",
            "collection1",
            "member1",
            initial=True
        )

        self.assertFalse(counted)

    def test_first_card_counted(self):

        self.settings["first_card_free"] = False

        counted = limits.check_generation(
            self.conn,
            "guild1",
            "collection1",
            "member1",
            initial=True
        )

        self.assertTrue(counted)

    def test_fourth_generation_blocked(self):

        for _ in range(3):
            self.add_event()

        self.assertEqual(
            self.allowance()["remaining"], 0
        )

        with self.assertRaises(
            limits.GenerationLimitReached
        ):
            limits.check_generation(
                self.conn,
                "guild1",
                "collection1",
                "member1"
            )

    def test_rolling_reset(self):

        self.add_event(0)
        self.add_event(1)
        self.add_event(2)

        self.conn.now = (
            self.anchor + timedelta(hours=6)
        )

        self.assertEqual(
            self.allowance()["remaining"], 1
        )

        self.conn.now += timedelta(hours=1)

        self.assertEqual(
            self.allowance()["remaining"], 2
        )

        self.conn.now += timedelta(hours=1)

        self.assertEqual(
            self.allowance()["remaining"], 3
        )

    def test_fixed_reset(self):

        self.settings["reset_mode"] = "fixed"

        self.add_event(0)
        self.add_event(1)
        self.add_event(2)

        self.conn.now = (
            self.anchor + timedelta(
                hours=5,
                minutes=59
            )
        )

        self.assertEqual(
            self.allowance()["remaining"], 0
        )

        self.conn.now += timedelta(minutes=1)

        self.assertEqual(
            self.allowance()["remaining"], 3
        )

    def test_member_isolation(self):

        self.add_event(user="member1")

        self.assertEqual(
            self.allowance("member1")["remaining"], 2
        )

        self.assertEqual(
            self.allowance("member2")["remaining"], 3
        )

    def test_collection_isolation(self):

        self.add_event(collection="collection1")

        self.assertEqual(
            self.allowance(
                collection="collection1"
            )["remaining"], 2
        )

        self.assertEqual(
            self.allowance(
                collection="collection2"
            )["remaining"], 3
        )

    def test_events_before_activation_ignored(self):

        self.add_event(-1)

        self.assertEqual(
            self.allowance()["remaining"], 3
        )

    def test_next_reset_timestamp(self):

        self.add_event()

        expected = (
            self.anchor + timedelta(hours=6)
        ).isoformat()

        self.assertEqual(
            self.allowance()["next_reset_at"],
            expected
        )

    def test_custom_generation_maximum(self):

        self.settings["max_generations"] = 5

        self.add_event()

        self.assertEqual(
            self.allowance()["remaining"], 4
        )


if __name__ == "__main__":
    unittest.main()
