"""Backend unit and API tests for Location-Based Traffic Assessment."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import requests
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import app  # noqa: E402
from src.traffic_analysis import (  # noqa: E402
    assess_location_congestion,
    clear_road_network_cache,
    fetch_osm_road_network,
)
from src.traffic_analysis.location_congestion import resolve_civil_time  # noqa: E402


class _DummyResponse:
    def __init__(self, status_code: int, json_data=None, json_exc: Exception | None = None) -> None:
        self.status_code = status_code
        self._json_data = json_data
        self._json_exc = json_exc

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._json_data


class LocationCongestionTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_road_network_cache()
        self.client = TestClient(app)
        self._tomtom_key_patch = patch(
            "src.traffic_analysis.location_congestion.get_tomtom_api_key",
            return_value=None,
        )
        self._tomtom_key_patch.start()
        self.addCleanup(self._tomtom_key_patch.stop)

    def tearDown(self) -> None:
        clear_road_network_cache()

    def _sample_rich_overpass(self):
        return {
            "elements": [
                {
                    "type": "way",
                    "id": 101,
                    "nodes": [1, 2, 3],
                    "tags": {
                        "highway": "primary",
                        "name": "MG Road",
                        "lanes": "4",
                        "maxspeed": "50",
                        "oneway": "no",
                    },
                },
                {
                    "type": "way",
                    "id": 102,
                    "nodes": [2, 4, 5],
                    "tags": {
                        "highway": "secondary",
                        "name": "Eluru Road",
                        "lanes": "2",
                        "junction": "roundabout",
                    },
                },
                {
                    "type": "node",
                    "id": 2,
                    "tags": {"highway": "traffic_signals"},
                },
            ]
        }

    def test_valid_coordinates_return_infrastructure_and_insufficient_data(self) -> None:
        def fake_post(*args, **kwargs):
            return _DummyResponse(200, self._sample_rich_overpass())

        with patch("src.traffic_analysis.location_congestion.requests.post", side_effect=fake_post):
            resp = self.client.post(
                "/api/location/congestion",
                json={"latitude": 16.5062, "longitude": 80.6480, "address": "MG Road, Vijayawada"},
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["location"]["latitude"], 16.5062)
        self.assertEqual(data["location"]["longitude"], 80.648)
        self.assertEqual(data["location"]["address"], "MG Road, Vijayawada")

        # Road infrastructure extracted cleanly
        net = data["road_network"]
        self.assertEqual(net["status"], "ok")
        self.assertEqual(net["vehicular_road_count"], 2)
        self.assertEqual(net["road_classifications"], {"primary": 1, "secondary": 1})
        self.assertEqual(net["road_names"], ["Eluru Road", "MG Road"])
        self.assertEqual(net["lane_info"]["roads_with_lanes"], 2)
        self.assertEqual(net["lane_info"]["average_known_lanes"], 3.0)
        self.assertEqual(net["junction_info"]["traffic_signal_nodes"], 1)
        self.assertEqual(net["junction_info"]["tagged_junctions"], 1)
        self.assertEqual(net["junction_info"]["shared_node_intersections"], 1)

        infra = data["infrastructure_context"]
        self.assertTrue(infra["available"])
        self.assertEqual(infra["dominant_highway"], "primary")
        self.assertEqual(data["temporal_context"]["timezone"], "Asia/Kolkata")

        # Without actual traffic observations, congestion estimate must be insufficient_data
        est = data["estimated_assessment"]
        self.assertFalse(est["available"])
        self.assertTrue(est["is_estimated"])
        self.assertEqual(est["status"], "insufficient_data")
        self.assertEqual(est["confidence"], "none")
        self.assertIsNone(est["congestion_level"])
        self.assertIsNone(est["congestion_score"])

        # Without approach-level observations, signal recommendation must be no_recommendation
        sig = data["signal_recommendation"]
        self.assertFalse(sig["available"])
        self.assertTrue(sig["is_estimated"])
        self.assertEqual(sig["status"], "no_recommendation")
        self.assertIsNone(sig["recommended_green_time_s"])
        self.assertEqual(sig["min_green_s"], 10)
        self.assertEqual(sig["max_green_s"], 60)
        self.assertEqual(sig["yellow_time_s"], 5)

    def test_timezone_asia_kolkata_for_india_and_utc_fallback_outside(self) -> None:
        # 03:00 UTC == 08:30 IST (+05:30) across all of India regardless of longitude
        utc_ts = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)

        for city, lat, lng in (
            ("Vijayawada", 16.5062, 80.6480),
            ("Mumbai", 19.0760, 72.8777),
            ("Kolkata", 22.5726, 88.3639),
        ):
            tc = resolve_civil_time(lat, lng, utc_now=utc_ts)
            self.assertEqual(tc["timezone"], "Asia/Kolkata", f"Failed IST tz for {city}")
            self.assertEqual(tc["utc_offset"], "+0530")
            self.assertEqual(tc["timezone_source"], "asia_kolkata_india_bounds")
            self.assertEqual(tc["local_hour"], 8.5)
            self.assertEqual(tc["time_window"], "typical_commute_hours")

        # Outside India -> explicit UTC fallback (not longitude / 15)
        for city, lat, lng in (
            ("London", 51.5074, -0.1278),
            ("Tokyo", 35.6762, 139.6503),
        ):
            tc = resolve_civil_time(lat, lng, utc_now=utc_ts)
            self.assertEqual(tc["timezone"], "UTC", f"Failed UTC fallback for {city}")
            self.assertEqual(tc["utc_offset"], "+0000")
            self.assertEqual(tc["timezone_source"], "utc_fallback")
            self.assertEqual(tc["local_hour"], 3.0)

    def test_invalid_coordinates_rejected(self) -> None:
        bad_payloads = [
            {"latitude": 91.0, "longitude": 80.0},
            {"latitude": -90.5, "longitude": 80.0},
            {"latitude": 16.5, "longitude": 181.0},
            {"latitude": 16.5, "longitude": -181.0},
            {"latitude": "not_a_number", "longitude": 80.0},
        ]
        for payload in bad_payloads:
            resp = self.client.post("/api/location/congestion", json=payload)
            self.assertEqual(resp.status_code, 422, f"Expected 422 for {payload}")

        with self.assertRaises(ValueError):
            assess_location_congestion(float("nan"), 80.0, use_cache=False)

    def test_empty_road_network_response(self) -> None:
        res = assess_location_congestion(
            0.0,
            0.0,
            http_post=lambda *a, **kw: _DummyResponse(200, {"elements": []}),
            use_cache=False,
        )
        self.assertEqual(res["road_network"]["status"], "empty")
        self.assertEqual(res["road_network"]["vehicular_road_count"], 0)
        self.assertEqual(res["estimated_assessment"]["status"], "insufficient_data")
        self.assertIsNone(res["estimated_assessment"]["congestion_score"])
        self.assertFalse(res["signal_recommendation"]["available"])
        self.assertEqual(res["signal_recommendation"]["status"], "no_recommendation")
        self.assertIsNone(res["signal_recommendation"]["recommended_green_time_s"])

    def test_external_api_timeout_handled_safely(self) -> None:
        def timeout_post(*args, **kwargs):
            raise requests.Timeout("Overpass timed out")

        with patch("src.traffic_analysis.location_congestion.requests.post", side_effect=timeout_post):
            resp = self.client.post(
                "/api/location/congestion",
                json={"latitude": 16.5062, "longitude": 80.6480},
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["road_network"]["status"], "timeout")
        self.assertEqual(data["estimated_assessment"]["status"], "insufficient_data")
        self.assertIsNone(data["estimated_assessment"]["congestion_score"])
        self.assertFalse(data["signal_recommendation"]["available"])

    def test_malformed_external_response_handled_safely(self) -> None:
        def malformed_post(*args, **kwargs):
            return _DummyResponse(200, json_exc=json.JSONDecodeError("bad json", "<html>", 0))

        res1 = assess_location_congestion(16.5, 80.6, http_post=malformed_post, use_cache=False)
        self.assertEqual(res1["road_network"]["status"], "malformed")
        self.assertEqual(res1["estimated_assessment"]["status"], "insufficient_data")
        self.assertFalse(res1["signal_recommendation"]["available"])

        def missing_elements_post(*args, **kwargs):
            return _DummyResponse(200, {"unexpected": "shape"})

        res2 = assess_location_congestion(16.5, 80.6, http_post=missing_elements_post, use_cache=False)
        self.assertEqual(res2["road_network"]["status"], "malformed")
        self.assertEqual(res2["estimated_assessment"]["status"], "insufficient_data")

    def test_missing_lane_information_not_invented(self) -> None:
        payload = {
            "elements": [
                {"type": "way", "id": 1, "nodes": [10, 11], "tags": {"highway": "primary", "name": "Bandar Road"}},
                {"type": "way", "id": 2, "nodes": [11, 12], "tags": {"highway": "secondary", "name": "Side St"}},
            ]
        }
        res = assess_location_congestion(
            16.5062,
            80.6480,
            http_post=lambda *a, **kw: _DummyResponse(200, payload),
            use_cache=False,
        )
        lane_info = res["road_network"]["lane_info"]
        self.assertEqual(lane_info["roads_with_lanes"], 0)
        self.assertEqual(lane_info["roads_missing_lanes"], 2)
        self.assertIsNone(lane_info["average_known_lanes"])
        self.assertIsNone(res["road_network"]["road_segments"][0]["lanes"])
        self.assertEqual(res["estimated_assessment"]["status"], "insufficient_data")
        self.assertIsNone(res["estimated_assessment"]["congestion_score"])

    def test_no_live_traffic_provider_and_historical_without_gps(self) -> None:
        res = assess_location_congestion(
            16.5062,
            80.6480,
            http_post=lambda *a, **kw: _DummyResponse(200, self._sample_rich_overpass()),
            use_cache=False,
        )
        live = res["live_traffic"]
        self.assertFalse(live["available"])
        self.assertEqual(live["status"], "unavailable")
        self.assertIsNone(live["congestion_level"])

        hist = res["historical_data"]
        self.assertEqual(hist["status"], "unavailable_for_location")
        self.assertFalse(hist["location_specific_available"])
        self.assertFalse(hist["gps_associated"])
        self.assertTrue(hist["general_samples_available"])
        self.assertIn("not", hist["note"].lower())

    def test_insufficient_data_and_signal_reference_constraints_preserved(self) -> None:
        sparse_payload = {
            "elements": [
                {"type": "way", "id": 99, "nodes": [1, 2], "tags": {"highway": "unclassified"}},
            ]
        }
        res = assess_location_congestion(
            16.5,
            80.6,
            http_post=lambda *a, **kw: _DummyResponse(200, sparse_payload),
            use_cache=False,
        )
        self.assertEqual(res["road_network"]["status"], "ok")
        self.assertEqual(res["estimated_assessment"]["status"], "insufficient_data")
        self.assertIsNone(res["estimated_assessment"]["congestion_score"])
        self.assertIsNone(res["estimated_assessment"]["congestion_level"])

        sig = res["signal_recommendation"]
        self.assertFalse(sig["available"])
        self.assertTrue(sig["is_estimated"])
        self.assertEqual(sig["status"], "no_recommendation")
        self.assertIsNone(sig["recommended_green_time_s"])
        self.assertEqual(sig["min_green_s"], 10)
        self.assertEqual(sig["max_green_s"], 60)
        self.assertEqual(sig["yellow_time_s"], 5)

    def test_caching_behavior_and_errors_not_cached(self) -> None:
        calls = 0

        def counting_post(*args, **kwargs):
            nonlocal calls
            calls += 1
            return _DummyResponse(200, self._sample_rich_overpass())

        first = fetch_osm_road_network(16.5062, 80.6480, http_post=counting_post, use_cache=True)
        second = fetch_osm_road_network(16.50621, 80.64802, http_post=counting_post, use_cache=True)
        self.assertEqual(calls, 1)
        self.assertFalse(first["cache"]["hit"])
        self.assertTrue(second["cache"]["hit"])

        clear_road_network_cache()
        err_calls = 0

        def fail_then_succeed(*args, **kwargs):
            nonlocal err_calls
            err_calls += 1
            if err_calls <= 3:
                raise requests.Timeout("transient")
            return _DummyResponse(200, self._sample_rich_overpass())

        r_fail = fetch_osm_road_network(17.0, 81.0, http_post=fail_then_succeed, use_cache=True)
        self.assertEqual(r_fail["status"], "timeout")
        r_retry = fetch_osm_road_network(17.0, 81.0, http_post=fail_then_succeed, use_cache=True)
        self.assertEqual(r_retry["status"], "ok")
        self.assertFalse(r_retry["cache"]["hit"])


class TomTomLiveTrafficTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_road_network_cache()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        clear_road_network_cache()

    @staticmethod
    def _make_tomtom_payload(
        current_speed=45,
        free_flow_speed=50,
        confidence=0.92,
        road_closure=False,
        frc="FRC3",
    ):
        return {
            "flowSegmentData": {
                "frc": frc,
                "currentSpeed": current_speed,
                "freeFlowSpeed": free_flow_speed,
                "currentTravelTime": 120,
                "freeFlowTravelTime": 100,
                "confidence": confidence,
                "roadClosure": road_closure,
                "coordinates": {
                    "coordinate": [
                        {"latitude": 16.5062, "longitude": 80.6480},
                        {"latitude": 16.5070, "longitude": 80.6490},
                    ]
                },
            }
        }

    @staticmethod
    def _sample_osm_payload():
        return {
            "elements": [
                {
                    "type": "way",
                    "id": 201,
                    "nodes": [1, 2],
                    "tags": {"highway": "primary", "name": "MG Road", "lanes": "4"},
                },
                {"type": "node", "id": 2, "tags": {"highway": "traffic_signals"}},
            ]
        }

    def test_valid_tomtom_response_and_osm_historical_preserved(self) -> None:
        fixed_utc = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
        tomtom_payload = self._make_tomtom_payload(current_speed=45, free_flow_speed=50, confidence=0.95)

        with patch("src.traffic_analysis.location_congestion.get_tomtom_api_key", return_value="dummy_key_123"), \
             patch("src.traffic_analysis.location_congestion.requests.get", return_value=_DummyResponse(200, tomtom_payload)) as mock_get, \
             patch("src.traffic_analysis.location_congestion.requests.post", return_value=_DummyResponse(200, self._sample_osm_payload())):
            resp = self.client.post(
                "/api/location/congestion",
                json={"latitude": 16.5062, "longitude": 80.6480, "address": "Vijayawada"},
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(mock_get.call_count, 1)
        called_args, called_kwargs = mock_get.call_args
        self.assertIn("flowSegmentData/absolute/10/json", called_args[0])
        self.assertEqual(called_kwargs["params"]["point"], "16.506200,80.648000")
        self.assertEqual(called_kwargs["params"]["key"], "dummy_key_123")

        live = data["live_traffic"]
        self.assertTrue(live["available"])
        self.assertEqual(live["status"], "available")
        self.assertEqual(live["provider"], "TomTom Traffic Flow API")
        self.assertEqual(live["current_speed_kmh"], 45.0)
        self.assertEqual(live["free_flow_speed_kmh"], 50.0)
        self.assertEqual(live["speed_ratio"], 0.9)
        self.assertEqual(live["confidence"], 0.95)
        self.assertFalse(live["road_closure"])
        self.assertEqual(live["frc"], "FRC3")
        self.assertEqual(len(live["coordinates"]), 2)
        self.assertEqual(live["congestion_level"], "LOW")
        self.assertEqual(live["congestion_score"], 10)
        self.assertTrue(live["observed_at"])

        est = data["estimated_assessment"]
        self.assertTrue(est["available"])
        self.assertEqual(est["status"], "available")
        self.assertEqual(est["congestion_level"], "LOW")
        self.assertEqual(est["congestion_score"], 10)

        # OSM infrastructure stays separated & historical stays non-GPS
        self.assertEqual(data["road_network"]["status"], "ok")
        self.assertEqual(data["infrastructure_context"]["dominant_highway"], "primary")
        self.assertFalse(data["historical_data"]["location_specific_available"])
        self.assertFalse(data["historical_data"]["gps_associated"])

        # Signal recommendation remains no_recommendation on single nearest-road segment
        sig = data["signal_recommendation"]
        self.assertFalse(sig["available"])
        self.assertEqual(sig["status"], "no_recommendation")
        self.assertIsNone(sig["recommended_green_time_s"])
        self.assertEqual(sig["min_green_s"], 10)
        self.assertEqual(sig["max_green_s"], 60)
        self.assertEqual(sig["yellow_time_s"], 5)

        # Ensure key is never exposed in response JSON
        self.assertNotIn("dummy_key_123", json.dumps(data))
        _ = fixed_utc

    def test_congestion_threshold_classifications(self) -> None:
        from src.traffic_analysis import assess_location_congestion

        cases = [
            ("low", 44, 50, False, "LOW", 12),        # ratio 0.88 >= 0.80
            ("moderate", 35, 50, False, "MODERATE", 30),  # ratio 0.70 in [0.60, 0.80)
            ("high", 22, 50, False, "HIGH", 56),      # ratio 0.44 in [0.30, 0.60)
            ("severe", 10, 50, False, "SEVERE", 80),  # ratio 0.20 < 0.30
            ("closure", 0, 50, True, "SEVERE", 100),  # confirmed roadClosure
        ]
        for label, cur, ff, closed, exp_level, exp_score in cases:
            payload = self._make_tomtom_payload(
                current_speed=cur, free_flow_speed=ff, confidence=0.90, road_closure=closed
            )
            res = assess_location_congestion(
                16.5062,
                80.6480,
                http_post=lambda *a, **kw: _DummyResponse(200, self._sample_osm_payload()),
                http_get=lambda *a, **kw: _DummyResponse(200, payload),
                tomtom_api_key="test_secret_key",
                use_cache=False,
            )
            self.assertEqual(res["live_traffic"]["congestion_level"], exp_level, label)
            self.assertEqual(res["live_traffic"]["congestion_score"], exp_score, label)
            self.assertEqual(res["estimated_assessment"]["congestion_level"], exp_level, label)
            self.assertEqual(res["estimated_assessment"]["congestion_score"], exp_score, label)
            self.assertEqual(res["signal_recommendation"]["status"], "no_recommendation", label)

    def test_missing_api_key_returns_unavailable(self) -> None:
        from src.traffic_analysis import fetch_tomtom_traffic

        with patch("src.traffic_analysis.location_congestion.get_tomtom_api_key", return_value=None):
            live = fetch_tomtom_traffic(16.5062, 80.6480)
        self.assertFalse(live["available"])
        self.assertEqual(live["status"], "unavailable")
        self.assertIsNone(live["congestion_level"])

    def test_http_403_and_429_and_timeout_and_invalid_json(self) -> None:
        from src.traffic_analysis import assess_location_congestion

        def run_with_get(fn):
            return assess_location_congestion(
                16.5062,
                80.6480,
                http_post=lambda *a, **kw: _DummyResponse(200, self._sample_osm_payload()),
                http_get=fn,
                tomtom_api_key="super_secret_token",
                use_cache=False,
            )

        r403 = run_with_get(lambda *a, **kw: _DummyResponse(403, {}))
        self.assertFalse(r403["live_traffic"]["available"])
        self.assertEqual(r403["live_traffic"]["status"], "unauthorized")
        self.assertEqual(r403["estimated_assessment"]["status"], "insufficient_data")

        r429 = run_with_get(lambda *a, **kw: _DummyResponse(429, {}))
        self.assertFalse(r429["live_traffic"]["available"])
        self.assertEqual(r429["live_traffic"]["status"], "rate_limited")
        self.assertEqual(r429["estimated_assessment"]["status"], "insufficient_data")

        def raise_timeout(*a, **kw):
            raise requests.Timeout("timed out https://api.tomtom.com/?key=super_secret_token")

        r_to = run_with_get(raise_timeout)
        self.assertFalse(r_to["live_traffic"]["available"])
        self.assertEqual(r_to["live_traffic"]["status"], "timeout")
        self.assertEqual(r_to["estimated_assessment"]["status"], "insufficient_data")
        self.assertNotIn("super_secret_token", json.dumps(r_to))

        r_bad_json = run_with_get(
            lambda *a, **kw: _DummyResponse(200, json_exc=json.JSONDecodeError("bad", "{", 0))
        )
        self.assertFalse(r_bad_json["live_traffic"]["available"])
        self.assertEqual(r_bad_json["live_traffic"]["status"], "malformed")
        self.assertEqual(r_bad_json["estimated_assessment"]["status"], "insufficient_data")

    def test_missing_speeds_zero_free_flow_and_low_confidence(self) -> None:
        from src.traffic_analysis import assess_location_congestion

        def run_payload(payload):
            return assess_location_congestion(
                16.5062,
                80.6480,
                http_post=lambda *a, **kw: _DummyResponse(200, self._sample_osm_payload()),
                http_get=lambda *a, **kw: _DummyResponse(200, payload),
                tomtom_api_key="test_key",
                use_cache=False,
            )

        # Missing currentSpeed / freeFlowSpeed
        missing_speed = {"flowSegmentData": {"confidence": 0.9, "roadClosure": False}}
        r_miss = run_payload(missing_speed)
        self.assertFalse(r_miss["live_traffic"]["available"])
        self.assertEqual(r_miss["live_traffic"]["status"], "insufficient_data")
        self.assertEqual(r_miss["estimated_assessment"]["status"], "insufficient_data")

        # Zero freeFlowSpeed
        zero_ff = self._make_tomtom_payload(current_speed=20, free_flow_speed=0, confidence=0.9)
        r_zero = run_payload(zero_ff)
        self.assertFalse(r_zero["live_traffic"]["available"])
        self.assertEqual(r_zero["live_traffic"]["status"], "insufficient_data")
        self.assertIsNone(r_zero["estimated_assessment"]["congestion_score"])

        # Low confidence (< 0.50)
        low_conf = self._make_tomtom_payload(current_speed=20, free_flow_speed=50, confidence=0.35)
        r_lowc = run_payload(low_conf)
        self.assertFalse(r_lowc["live_traffic"]["available"])
        self.assertEqual(r_lowc["live_traffic"]["status"], "insufficient_data")
        self.assertEqual(r_lowc["live_traffic"]["confidence"], 0.35)
        self.assertEqual(r_lowc["estimated_assessment"]["status"], "insufficient_data")


if __name__ == "__main__":
    unittest.main(verbosity=2)
