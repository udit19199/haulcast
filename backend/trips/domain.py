from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum

TrackPoint = tuple[float, float, int]
Cell = tuple[float, float]
MilesByLevel = tuple[float, float, float, float, float]


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


@dataclass(frozen=True)
class Place:
    label: str
    lon: float
    lat: float


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Levels:
    wind: Level
    rain: Level
    snow: Level


@dataclass(frozen=True)
class Assessment:
    levels: Levels
    level: Level
    cause: str


@dataclass(frozen=True)
class RouteOption:
    name: str
    duration_s: int
    track: list[TrackPoint]


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    lon: float
    lat: float
    eta: datetime
    covers_mi: float
    weather: Weather
    levels: Levels
    level: Level
    cause: str


@dataclass(frozen=True)
class RouteSummary:
    miles_by_level: MilesByLevel
    avg_risk: float
    worst: Level


@dataclass(frozen=True)
class Route:
    id: str
    name: str
    distance_mi: float
    duration_s: int
    arrival: datetime
    track: list[TrackPoint]
    checkpoints: list[Checkpoint]
    summary: RouteSummary


@dataclass(frozen=True)
class HeatmapCell:
    lon: float
    lat: float
    levels: list[Level]


@dataclass(frozen=True)
class Heatmap:
    cell_deg: float
    start: datetime
    cells: list[HeatmapCell]


@dataclass(frozen=True)
class HourlyWeather:
    series: dict[Cell, list[Weather]]
    as_of: datetime | None


@dataclass(frozen=True)
class Plan:
    departure: datetime
    load_lb: int
    interval_mi: int
    recommended_id: str
    reason: str
    routes: list[Route]
    heatmap: Heatmap
    weather_as_of: datetime | None
