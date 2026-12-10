"""Open-Meteo hourly forecast, cached per cell as one week-long series from its start hour."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import time

from django.core.cache import cache
from pydantic import BaseModel, ValidationError

from trips.domain import Cell, HourlyWeather, Weather
from trips.remote import ProviderError, chunks, get_json, on_hour

OPEN_METEO_URL = os.environ.get("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
SERVICE = "The weather service"
OPENMETEO_FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
MAX_GAP_FILL_HOURS = 3
FRESH_SECONDS = 30 * 60
KEEP_SECONDS = 24 * 60 * 60
FETCH_HOURS = 7 * 24
HORIZON_DAYS = 15


class _Hourly(BaseModel):
    time: list[datetime]
    wind_speed_10m: list[float | None]
    wind_gusts_10m: list[float | None]
    rain: list[float | None]
    showers: list[float | None]
    snowfall: list[float | None]


class _Forecast(BaseModel):
    hourly: _Hourly


def hourly(cells: list[Cell], start: datetime, end: datetime) -> HourlyWeather:
    start = on_hour(start)
    hours = max(1, int((on_hour(end) - start).total_seconds() // 3600) + 1)
    now = time()

    keys = {cell: _cache_key(cell) for cell in cells}
    cached = cache.get_many(list(keys.values()))

    series: dict[Cell, list[Weather]] = {}
    stale: dict[Cell, tuple[float, list[Weather]]] = {}
    missing: list[Cell] = []
    for cell, key in keys.items():
        entry = cached.get(key)
        window = _cached_window(entry, start, hours)
        if entry is None or window is None:
            missing.append(cell)
        elif now - entry[0] < FRESH_SECONDS:
            series[cell] = window
        else:
            missing.append(cell)
            stale[cell] = (entry[0], window)

    today = datetime.fromtimestamp(now, UTC).replace(hour=23, minute=0, second=0, microsecond=0)
    horizon_hours = int((today + timedelta(days=HORIZON_DAYS) - start).total_seconds() // 3600) + 1
    fetch_hours = max(hours, min(FETCH_HOURS, horizon_hours))
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(_fetch, chunk, start, fetch_hours, now) for chunk in chunks(missing, 100)
        ]
    refused = None
    for future in futures:
        error = future.exception()
        if error is None:
            series.update((cell, forecast[:hours]) for cell, forecast in future.result().items())
        elif not isinstance(error, ProviderError) or len(stale) < len(missing):
            raise error
        else:
            refused = error
    if refused is None:
        return HourlyWeather(series, None)
    kept = {cell: entry for cell, entry in stale.items() if cell not in series}
    series.update((cell, window) for cell, (_at, window) in kept.items())
    return HourlyWeather(series, datetime.fromtimestamp(min(at for at, _ in kept.values()), UTC))


def _fetch(
    cells: list[Cell], start: datetime, hours: int, fetched_at: float
) -> dict[Cell, list[Weather]]:
    end = start + timedelta(hours=hours - 1)
    data = get_json(
        OPEN_METEO_URL,
        {
            "latitude": ",".join(f"{cell[1]:.2f}" for cell in cells),
            "longitude": ",".join(f"{cell[0]:.2f}" for cell in cells),
            "hourly": ",".join(OPENMETEO_FIELDS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        },
        SERVICE,
    )
    items = [data] if isinstance(data, dict) else data
    if not isinstance(items, list) or len(items) != len(cells):
        raise ProviderError(f"{SERVICE} returned an unexpected response.")

    try:
        forecasts = [_Forecast.model_validate(item).hourly for item in items]
    except ValidationError:
        raise ProviderError(f"{SERVICE} returned an unexpected response.") from None

    result: dict[Cell, list[Weather]] = {}
    for cell, block in zip(cells, forecasts, strict=True):
        fields = {name: getattr(block, name) for name in OPENMETEO_FIELDS}
        if (
            len(block.time) != hours
            or block.time[0].replace(tzinfo=UTC) != start
            or any(len(values) != hours for values in fields.values())
        ):
            raise ProviderError(f"{SERVICE} returned an unexpected response.")

        wind, gust, rain, showers, snow = (_fill_gaps(fields[name]) for name in OPENMETEO_FIELDS)
        gust = gust or wind
        if wind is None or rain is None or showers is None or snow is None or gust is None:
            raise ProviderError(f"{SERVICE} returned incomplete data.")

        forecast = [
            Weather(
                wind_mph=wind[hour],
                gust_mph=gust[hour],
                rain_in_hr=rain[hour] + showers[hour],
                snow_in_hr=snow[hour],
            )
            for hour in range(hours)
        ]
        result[cell] = forecast
    cache.set_many(
        {_cache_key(cell): (fetched_at, start, forecast) for cell, forecast in result.items()},
        KEEP_SECONDS,
    )
    return result


def _fill_gaps(values: list[float | None]) -> list[float] | None:
    known = [(index, value) for index, value in enumerate(values) if value is not None]
    if not known:
        return None
    filled: list[float] = []
    for index, value in enumerate(values):
        if value is None:
            near = min(known, key=lambda pair: abs(pair[0] - index))
            if abs(near[0] - index) > MAX_GAP_FILL_HOURS:
                raise ProviderError(f"{SERVICE} returned incomplete data.")
            value = near[1]
        filled.append(value)
    return filled


def _cached_window(
    entry: tuple[float, datetime, list[Weather]] | None, start: datetime, hours: int
) -> list[Weather] | None:
    if entry is None:
        return None
    _fetched_at, cached_start, forecast = entry
    offset = int((start - cached_start).total_seconds() // 3600)
    if offset < 0 or offset + hours > len(forecast):
        return None
    return forecast[offset : offset + hours]


def _cache_key(cell: Cell) -> str:
    return f"weather:{cell[0]:.2f}:{cell[1]:.2f}"
