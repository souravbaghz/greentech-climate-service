"""Unit tests - run with:  python -m unittest discover -s tests -v"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "aws")]
import climate_core as core  # noqa: E402
import lambda_function  # noqa: E402

FAKE_OWM = {
    "coord": {"lat": 12.97, "lon": 77.59}, "name": "Bengaluru", "sys": {"country": "IN"},
    "dt": 1700000000, "main": {"temp": 31.0, "feels_like": 33.0, "humidity": 60, "pressure": 1010},
    "wind": {"speed": 4.0}, "clouds": {"all": 20}, "weather": [{"description": "few clouds"}],
}
FAKE_AIR = {"list": [{"main": {"aqi": 3}, "components": {"pm2_5": 30.1, "pm10": 50.2, "co": 300, "no2": 12}}]}


def fake_get_json(url, params):
    assert url.startswith("https://")
    return FAKE_AIR if "air_pollution" in url else FAKE_OWM


class HistoryTests(unittest.TestCase):
    def test_dataset_loaded(self):
        self.assertGreater(len(core.load_history()), 1000)
        self.assertIn("India", core.list_countries())

    def test_summary_world(self):
        s = core.historical_summary("World", 1990, 2020)
        self.assertEqual(s["years"]["from"], 1990)
        self.assertEqual(s["years"]["to"], 2020)
        self.assertGreater(s["co2"]["trend_mt_per_year"], 0)
        self.assertGreater(s["global_temperature_anomaly"]["trend_c_per_decade"], 0)
        self.assertGreater(s["co2_temperature_correlation"], 0.5)

    def test_aliases_and_iso(self):
        self.assertEqual(core.historical_summary("usa")["country"], "United States")
        self.assertEqual(core.historical_summary("IND")["country"], "India")

    def test_unknown_country(self):
        with self.assertRaises(core.ApiError) as e:
            core.historical_summary("Atlantis")
        self.assertEqual(e.exception.status, 404)


class WeatherTests(unittest.TestCase):
    def setUp(self):
        core._weather_cache.clear()

    @mock.patch.dict("os.environ", {"OPENWEATHER_API_KEY": "test"})
    @mock.patch.object(core, "_get_json", side_effect=fake_get_json)
    def test_owm_and_derived(self, _):
        w = core.fetch_live_weather("Bengaluru")
        self.assertEqual(w["source"], "openweathermap")
        self.assertEqual(w["air_quality"]["aqi"], 3)
        self.assertGreater(w["derived"]["heat_index_c"], 31)
        self.assertEqual(w["derived"]["cooling_degree_c"], 13.0)
        self.assertEqual(core.fetch_live_weather("Bengaluru")["cache"], "hit")

    def test_validation(self):
        for args in [(None, None, None), (None, "abc", "1"), (None, 95, 0)]:
            with self.assertRaises(core.ApiError):
                core.fetch_live_weather(*args)

    @mock.patch.dict("os.environ", {"OPENWEATHER_API_KEY": "test"})
    @mock.patch.object(core, "_get_json", side_effect=fake_get_json)
    def test_insight_combines_sources(self, _):
        i = core.climate_insight("Bengaluru")
        self.assertEqual(i["country_history"]["country"], "India")   # inferred from OWM country code
        self.assertTrue(0 <= i["sustainability_score"]["value"] <= 100)
        self.assertTrue(i["recommendations"])


class ProcessTests(unittest.TestCase):
    def test_json(self):
        rows = [{"year": 2000 + i, "temp": 14 + 0.02 * i, "label": "x"} for i in range(20)]
        r = core.process_dataset(json.dumps(rows))
        self.assertEqual(r["rows"], 20)
        self.assertEqual(r["index_column"], "year")
        self.assertAlmostEqual(r["stats"]["temp"]["trend_per_year"], 0.02, places=6)

    def test_csv(self):
        r = core.process_dataset("year,co2\n2000,1\n2001,2\n2002,3\n", "text/csv")
        self.assertEqual(r["stats"]["co2"]["mean"], 2)

    def test_bad(self):
        for body in ["", "not json", "[]", '[{"a":"b"}]']:
            with self.assertRaises(core.ApiError):
                core.process_dataset(body)


class RouterAndAdapterTests(unittest.TestCase):
    def test_router(self):
        st, p = core.handle("GET", "/api/health", {})
        self.assertEqual(st, 200)
        self.assertIn("instance_id", p["meta"])
        self.assertEqual(core.handle("GET", "/nope", {})[0], 404)
        self.assertEqual(core.handle("GET", "/history", {"country": ["India"], "series": ["false"]})[0], 200)

    def test_lambda_event(self):
        event = {"rawPath": "/history", "queryStringParameters": {"country": "Germany", "from": "2000"},
                 "requestContext": {"http": {"method": "GET"}, "stage": "$default",
                                    "authorizer": {"jwt": {"claims": {"client_id": "abc"}}}},
                 "headers": {}}
        r = lambda_function.lambda_handler(event, None)
        self.assertEqual(r["statusCode"], 200)
        body = json.loads(r["body"])
        self.assertEqual(body["data"]["country"], "Germany")
        self.assertEqual(body["meta"]["provider"], "aws-lambda")
        self.assertEqual(body["meta"]["oauth_client"], "abc")
        self.assertIn("Strict-Transport-Security", r["headers"])

    def test_lambda_post(self):
        event = {"rawPath": "/process", "body": '[{"year":1,"v":2},{"year":2,"v":4}]',
                 "requestContext": {"http": {"method": "POST"}},
                 "headers": {"Content-Type": "application/json"}}
        r = lambda_function.lambda_handler(event, None)
        self.assertEqual(r["statusCode"], 200)


if __name__ == "__main__":
    unittest.main()
