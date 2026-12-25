"""Build clima.ics: one all-day event per day with low/high temperature and chance of precipitation.

The description holds the sky of the day and, on a second line, the 24 hourly WMO weather codes.
"""
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

URL = (
    "https://api.open-meteo.com/v1/forecast?latitude=49.2838&longitude=-122.7932"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"
    "&hourly=weather_code"
    "&timezone=America%2FVancouver&forecast_days=16"
)
# Hourly codes from Environment Canada's models: high resolution for about 2 days, coarser after that.
CANADA = (
    "https://api.open-meteo.com/v1/forecast?latitude=49.2838&longitude=-122.7932"
    "&hourly=weather_code&models=gem_seamless&timezone=America%2FVancouver&forecast_days=16"
)
NAMES = [(0, "Clear"), (2, "Partly cloudy"), (3, "Overcast"), (48, "Fog"), (57, "Drizzle"),
         (67, "Rain"), (77, "Snow"), (82, "Rain showers"), (86, "Snow showers"), (99, "Thunderstorm")]


def sky(code):
    return "" if code is None else next((name for top, name in NAMES if code <= top), "")


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def merge(data, canada):  # the Canadian code where there is one, else the first forecast's
    near = dict(zip(canada["hourly"]["time"], canada["hourly"]["weather_code"]))
    h = data["hourly"]
    h["weather_code"] = [c if near.get(t) is None else near[t] for t, c in zip(h["time"], h["weather_code"])]


def hours(data, day):
    h = data.get("hourly", {})
    codes = [c for t, c in zip(h.get("time", []), h.get("weather_code", [])) if t.startswith(day)]
    return "\\nhours " + ",".join(map(str, codes)) if len(codes) == 24 and None not in codes else ""


def fold(line):  # calendar lines hold 75 bytes at most
    return line if len(line) <= 70 else line[:70] + "\r\n " + fold(line[70:])


def build(data, stamp):
    d = data["daily"]
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//clima-coquitlam//EN", "CALSCALE:GREGORIAN",
           "METHOD:PUBLISH", "X-WR-CALNAME:Clima Coquitlam", "X-WR-TIMEZONE:America/Vancouver",
           "REFRESH-INTERVAL;VALUE=DURATION:PT3H", "X-PUBLISHED-TTL:PT3H"]
    for day, high, low, pop, code in zip(d["time"], d["temperature_2m_max"], d["temperature_2m_min"],
                                         d["precipitation_probability_max"], d["weather_code"]):
        if high is None or low is None:
            continue
        start = date.fromisoformat(day)
        title = f"{round(low)}°/{round(high)}°" + ("" if pop is None else f" {round(pop)}%")
        out += ["BEGIN:VEVENT", f"UID:{start:%Y%m%d}@clima-coquitlam", f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{start + timedelta(1):%Y%m%d}",
                f"SUMMARY:{title}", fold(f"DESCRIPTION:{sky(code)}{hours(data, day)}"), "TRANSP:TRANSPARENT", "END:VEVENT"]
    if out[-1] != "END:VEVENT":
        raise SystemExit("The forecast came back empty; keeping the last calendar.")
    return "\r\n".join(out + ["END:VCALENDAR", ""])


if __name__ == "__main__":
    if len(sys.argv) > 1:  # a saved reply, for testing
        reply = json.load(open(sys.argv[1], encoding="utf-8"))
    else:
        reply = fetch(URL)
        try:
            merge(reply, fetch(CANADA))
        except (OSError, KeyError, ValueError) as e:
            print("Canadian model not available, using the first forecast:", e)
    with open("clima.ics", "w", encoding="utf-8", newline="") as f:
        f.write(build(reply, f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"))
