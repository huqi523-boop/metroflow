import unittest
from unittest.mock import Mock

import app
import database


class EnglishContractTests(unittest.TestCase):
    def test_missing_request_header_is_reported_in_english(self):
        handler = app.Handler.__new__(app.Handler)
        handler.path = "/api/publish"
        handler.headers = {}
        handler.respond = Mock()
        handler.do_POST()
        handler.respond.assert_called_once_with(
            {"error": "Missing request verification header"}, 403
        )

    def test_invalid_import_counts_are_reported_in_english(self):
        with self.assertRaisesRegex(ValueError, "Trip counts must be integers"):
            database.count_of("-1")

    def test_empty_release_is_rejected_in_english(self):
        with self.assertRaisesRegex(ValueError, "Enter a release name"):
            database.publish("", [])

    def test_peak_labels_and_keys(self):
        self.assertEqual(
            [(key, label) for key, label, _, _ in app.PEAK_PERIODS],
            [("morning", "Morning peak"), ("evening", "Evening peak")],
        )
