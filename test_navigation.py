import unittest

from qarjy.routes import PRIMARY, SECONDARY, TRANSITIONS
from tools.verify_navigation import PASSED, collect_evidence


class NavigationTests(unittest.TestCase):
    def test_routes_match_the_48_screen_transitions(self):
        expected = {(origin, destination) for origin in PRIMARY for destination in PRIMARY
                    if origin != destination}
        for destination, (origin, _) in SECONDARY.items():
            expected.update(((origin, destination), (destination, origin)))
        actual = {(origin, destination) for origin, targets in TRANSITIONS.items()
                  for destination in targets}
        self.assertEqual(len(actual), 48)
        self.assertEqual(actual, expected)

    def test_each_navigation_click_renders_its_screen_at_minimum_size(self):
        rows = collect_evidence()
        self.assertEqual(len(rows), 48)
        for row in rows:
            with self.subTest(origin=row['origin'], destination=row['destination']):
                self.assertEqual(row['result'], PASSED, row['evidence'])
