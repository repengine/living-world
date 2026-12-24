"""Time units and dates independent of the current world."""

from . import DAY

H = 3600
YEAR = 365
SEASONS = ("spring", "summer", "autumn", "winter")


def timestamp(seconds: int) -> str:
    day, t = divmod(seconds, DAY)
    return f"Year {day // YEAR + 1}, day {day % YEAR + 1} · {t // H:02}:{t // 60 % 60:02}"
