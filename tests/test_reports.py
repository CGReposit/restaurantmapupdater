"""Offline regression tests. No credentials or external requests required."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_places
import common
import find_new
import report


def config(*entries):
    return {"city": "Amsterdam", "criteria": "Independent", "restaurants": list(entries)}


def saved(pid="one", name="Café One", address="Straat 1, Amsterdam"):
    return {"name": name, "address": address, "place_id": pid}


def place(pid="one", **changes):
    return {"id": pid, "displayName": {"text": "Cafe One"}, "businessStatus": "OPERATIONAL",
            "formattedAddress": "Straat 1, 1234 AB Amsterdam, NL", **changes}


def response(data, status=200):
    result = Mock(status_code=status)
    result.json.return_value = data
    if status >= 400:
        result.raise_for_status.side_effect = requests.HTTPError(response=result)
    return result


class ConfigTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "restaurants.yml"
            path.write_text(text, encoding="utf-8")
            return common.load_config(path)

    def test_commented_list_is_empty(self):
        cfg = self.load("city: Amsterdam\nrestaurants:\n  # - name: Example")
        self.assertEqual(cfg["restaurants"], [])
        self.assertIn("empty", report.preview(cfg)[0])

    def test_reject_invalid_entries_and_duplicates(self):
        for text in ("", "city: Test", "city: Test\nrestaurants: {}", "restaurants: [",
                     "city: Test\nrestaurants: [null]", "city: Test\nrestaurants: [{name: 42}]",
                     "city: Test\nrestaurants: [{name: One, place_id: x/y}]",
                     "city: Test\nrestaurants: [{name: One}, {name: ONE}]",
                     "city: Test\nrestaurants: [{name: One, place_id: x}, {name: Two, place_id: x}]"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.load(text)

    def test_distinct_branches_and_optional_fields(self):
        cfg = self.load("city: Test\nrestaurants: [{name: A, address: West}, {name: A, address: East}]")
        self.assertEqual(cfg["restaurants"][1]["place_id"], "")

    def test_cli_preview_can_run_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "restaurants.yml").write_text(
                'city: Amsterdam\nrestaurants:\n  - name: "Café & Co [1]"\n', encoding="utf-8")
            cmd = [sys.executable, str(SCRIPTS / "report.py"), "--preview"]
            result = subprocess.run(cmd, cwd=folder, check=True, capture_output=True, text=True)
            self.assertEqual(result.stdout, (path / "report.md").read_text(encoding="utf-8"))
            self.assertIn("Caf%C3%A9%20%26%20Co%20%5B1%5D%2C%20Amsterdam", result.stdout)

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_keys(self):
        self.assertFalse(report.generate(config())[1])
        body, failed = report.generate(config(saved()))
        self.assertTrue(failed)
        self.assertIn("GOOGLE_MAPS_API_KEY", body)
        self.assertIn("Optional search skipped", body)


@patch.dict(os.environ, {"GOOGLE_MAPS_API_KEY": "dummy"}, clear=True)
class PlaceTests(unittest.TestCase):
    @patch("requests.get")
    def test_verified_listing_and_postcode(self, get):
        get.return_value = response(place())
        body, failed = check_places.generate(config(saved()))
        self.assertFalse(failed)
        self.assertIn("1 unchanged", body)
        self.assertIn("movedPlaceId", get.call_args.kwargs["headers"]["X-Goog-FieldMask"])

    @patch("requests.get")
    def test_rename_address_and_status(self, get):
        for status, expected in (("CLOSED_TEMPORARILY", "temporarily closed"),
                                 ("CLOSED_PERMANENTLY", "permanently closed"),
                                 (None, "status unconfirmed")):
            with self.subTest(status=status):
                get.return_value = response(place(businessStatus=status, displayName={"text": "New"},
                                                  formattedAddress="Straat 10, Amsterdam"))
                body, failed = check_places.generate(config(saved()))
                self.assertFalse(failed)
                self.assertIn(expected, body)
                self.assertIn("Check address", body)
                self.assertIn("Check listing name", body)

    @patch("requests.get")
    def test_relocation_is_not_a_closure(self, get):
        old = place(businessStatus="CLOSED_PERMANENTLY", movedPlaceId="two")
        get.side_effect = [response(old), response(place("two", formattedAddress="North 25"))]
        body, failed = check_places.generate(config(saved()))
        self.assertFalse(failed)
        self.assertIn("moved", body)
        self.assertIn("place_id: two", body)
        self.assertIn("North%2025", body)
        self.assertNotIn("permanently closed", body)

    @patch("requests.get")
    def test_relocation_loop_stops(self, get):
        get.return_value = response(place(movedPlaceId="one"))
        body, _ = check_places.generate(config(saved()))
        self.assertEqual(get.call_count, 2)
        self.assertIn("relocation history", body)

    @patch("requests.post")
    @patch("requests.get")
    def test_missing_id_and_unpinned_search_need_confirmation(self, get, post):
        get.return_value = response({}, 404)
        post.return_value = response({"places": [place("other")]})
        body, failed = check_places.generate(config(saved(), saved("", name="Another")))
        self.assertFalse(failed)
        self.assertIn("Saved ID no longer found", body)
        self.assertIn("2 to review", body)
        self.assertEqual(body.count("Verify match"), 2)
        self.assertIn("place_id: other", body)

    @patch("requests.post")
    def test_no_result(self, post):
        post.return_value = response({})
        body, _ = check_places.generate(config(saved("")))
        self.assertIn("No listing found", body)

    @patch("requests.get")
    def test_errors_do_not_hide_remaining_checks_or_leak_details(self, get):
        get.side_effect = [requests.Timeout("secret"), response({}, 403), response(place())]
        body, failed = report.generate(config(saved("x"), saved("y"), saved()))
        self.assertTrue(failed)
        self.assertIn("Incomplete report", body)
        self.assertIn("1 unchanged", body)
        self.assertIn("2 failed", body)
        self.assertIn("HTTP 403", body)
        self.assertNotIn("secret", body)


URL = "https://example.org/opening"
ITEM = {"name": "New", "address": "West 1", "why": "Opens in May", "source_url": URL}


def search_reply(text, sources=(URL,)):
    return {"stop_reason": "end_turn", "content": [
        {"type": "text", "text": "Searching..."},
        {"type": "web_search_tool_result",
         "content": [{"type": "web_search_result", "url": url} for url in sources]},
        {"type": "text", "text": text},
    ]}


@patch.dict(os.environ, {"ANTHROPIC_API_KEY": "dummy"}, clear=True)
class OpeningTests(unittest.TestCase):
    @patch("requests.post")
    def test_sourced_unique_candidates_only(self, post):
        items = [ITEM, dict(ITEM, name="NEW"), dict(ITEM, name="cafe one")]
        post.return_value = response(search_reply("```json\n" + json.dumps(items) + "\n```"))
        body, failed = find_new.generate(config(saved()))
        self.assertFalse(failed)
        self.assertEqual(body.count("- [ ]"), 1)
        self.assertIn(f"[Source](<{URL}>)", body)
        self.assertIn("Apple Maps", body)

    @patch("requests.post")
    def test_invalid_or_injected_results_do_not_suppress_valid_ones(self, post):
        items = [dict(ITEM, name="[@here](bad)\n# Surprise"), None,
                 dict(ITEM, source_url="https://unverified.test"),
                 dict(ITEM, source_url="javascript:alert(1)")]
        post.return_value = response(search_reply(json.dumps(items), (URL, "javascript:alert(1)")))
        body, failed = find_new.generate(config())
        self.assertTrue(failed)
        self.assertIn("Excluded 3", body)
        self.assertEqual(body.count("- [ ]"), 1)
        self.assertIn(r"\[&#64;here\](bad)", body)
        for token in ("javascript:", "unverified.test", "@here", "\n# Surprise"):
            self.assertNotIn(token, body)

    @patch("requests.post")
    def test_empty_search_is_distinct_from_a_failed_search(self, post):
        post.return_value = response(search_reply("[]", ()))
        body, failed = find_new.generate(config())
        self.assertFalse(failed)
        self.assertIn("No new candidates", body)
        error = search_reply("[]")
        error["content"][1]["content"] = {"type": "web_search_tool_result_error"}
        for result in (error, search_reply("invalid"), dict(search_reply("[]"), stop_reason="max_tokens"),
                       {"stop_reason": "end_turn", "content": [{"type": "text", "text": "[]"}]}):
            with self.subTest(result=result):
                post.return_value = response(result)
                body, failed = find_new.generate(config())
                self.assertTrue(failed)
                self.assertNotIn("No new candidates", body)


if __name__ == "__main__":
    unittest.main()
