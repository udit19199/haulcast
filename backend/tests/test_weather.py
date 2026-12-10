import json
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from time import time
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import SimpleTestCase

from trips import demo, weather
from trips.planner import PlanRequest, plan_trip
from trips.providers import Providers
from trips.remote import ProviderError

LIVE = Providers(geocode=demo.geocode, routes=demo.routes_for, hourly=weather.hourly)
DALLAS, CHICAGO = demo.DEMO_CITIES[0], demo.DEMO_CITIES[1]


class FakeOpenMeteo(HTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.locations: list[int] = []
        self.served: list[int] = []
        self.refuse = False
        self.allowed: int | None = None
        self.wind = 1.0


class Handler(BaseHTTPRequestHandler):
    server: FakeOpenMeteo

    def do_GET(self) -> None:
        query = {key: values[0] for key, values in parse_qs(urlparse(self.path).query).items()}
        count = len(query["latitude"].split(","))
        self.server.locations.append(count)
        if self.server.refuse or len(self.server.served) == self.server.allowed:
            self.reply(429, {"error": True, "reason": "Daily API request limit exceeded."})
            return
        start = datetime.fromisoformat(query["start_hour"])
        hours = int((datetime.fromisoformat(query["end_hour"]) - start).total_seconds()) // 3600 + 1
        times = [(start + timedelta(hours=hour)).isoformat() for hour in range(hours)]
        values = {name: [1.0] * hours for name in weather.OPENMETEO_FIELDS}
        item = {"hourly": {"time": times} | values | {"wind_speed_10m": [self.server.wind] * hours}}
        self.server.served.append(count)
        self.reply(200, [item] * count if count > 1 else item)

    def reply(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args: object) -> None:
        pass


class WeatherBudgetTests(SimpleTestCase):
    def setUp(self) -> None:
        cache.clear()
        self.upstream = FakeOpenMeteo()
        Thread(target=self.upstream.serve_forever, daemon=True).start()
        self.addCleanup(self.upstream.server_close)
        self.addCleanup(self.upstream.shutdown)
        url = f"http://127.0.0.1:{self.upstream.server_port}/v1/forecast"
        patcher = mock.patch.object(weather, "OPEN_METEO_URL", url)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.departure = datetime.now(UTC) + timedelta(hours=1)

    def plan(self, hours_later: int = 0, load_lb: int = 45_000, interval_mi: int = 25):
        departure = self.departure + timedelta(hours=hours_later)
        return plan_trip(PlanRequest(DALLAS, CHICAGO, departure, load_lb, interval_mi), LIVE)

    def test_cold_plan_bills_one_call_per_cell(self) -> None:
        plan = self.plan()
        self.assertEqual(sum(self.upstream.locations), len(plan.heatmap.cells))
        self.assertEqual(sum(self.upstream.locations), 110)
        self.assertEqual(len(self.upstream.locations), 2)
        self.assertIsNone(plan.weather_as_of)

    def test_replans_within_the_week_reuse_the_forecast(self) -> None:
        self.plan()
        self.plan(load_lb=20_000)
        self.plan(interval_mi=10)
        self.plan(hours_later=3)
        self.plan(hours_later=24)
        self.plan(hours_later=96)
        self.assertEqual(sum(self.upstream.locations), 110)

    def test_forecast_refreshes_after_thirty_minutes(self) -> None:
        self.plan()
        with mock.patch.object(weather, "time", return_value=time() + 31 * 60):
            plan = self.plan()
        self.assertEqual(sum(self.upstream.locations), 220)
        self.assertIsNone(plan.weather_as_of)

    def test_refused_upstream_serves_last_forecast_with_its_time(self) -> None:
        fetched_at = datetime.now(UTC)
        self.plan()
        self.upstream.refuse = True
        with mock.patch.object(weather, "time", return_value=time() + 3 * 60 * 60):
            plan = self.plan(hours_later=2)
        assert plan.weather_as_of is not None
        self.assertLess(abs(plan.weather_as_of - fetched_at), timedelta(seconds=5))

    def test_partly_refused_upstream_keeps_the_cells_it_did_fetch(self) -> None:
        fetched_at = datetime.now(UTC)
        plan = self.plan()
        cells = [(cell.lon, cell.lat) for cell in plan.heatmap.cells]
        self.upstream.allowed = len(self.upstream.served) + 1
        self.upstream.wind = 2.0
        with mock.patch.object(weather, "time", return_value=time() + 60 * 60):
            result = weather.hourly(cells, self.departure, self.departure + timedelta(hours=48))
        refreshed = sum(series[0].wind_mph == 2.0 for series in result.series.values())
        self.assertEqual(refreshed, self.upstream.served[-1])
        assert result.as_of is not None
        self.assertLess(abs(result.as_of - fetched_at), timedelta(seconds=5))

    def test_refused_upstream_without_a_forecast_fails(self) -> None:
        self.upstream.refuse = True
        with self.assertRaises(ProviderError):
            self.plan()
