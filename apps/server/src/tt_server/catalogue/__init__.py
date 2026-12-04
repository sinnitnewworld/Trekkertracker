"""Trails that well-known organisers run regularly, for planning a trek (PRD D73).

Reference data shipped with the server, not personal data and not partner data: organisers are listed from their
public websites. Each trail's points (trailhead, high point, camp) come from a named published source and are good
to about 1 km. They centre the map and size the trail's offline map pack; they are never used for alerts. The path
itself comes from a GPX file or OpenStreetMap, as a route on the site's map. Drone permission is not checked for
any trail (D50): patrols stay off until the site records its permission.
"""
import functools
import json
import pathlib

from .. import maps

MARGIN_M = 5000


@functools.cache
def data() -> dict:
    return json.loads((pathlib.Path(__file__).parent / "trails.json").read_text())


def trail(trail_id: str) -> dict | None:
    return next((t for t in data()["trails"] if t["id"] == trail_id), None)


def organiser(organiser_id: str) -> dict | None:
    return next((o for o in data()["organisers"] if o["id"] == organiser_id), None)


def has_points(t: dict) -> bool:
    return bool(t["points"])


def bbox(t: dict) -> tuple[float, float, float, float]:
    return maps.bbox_around([(p["lon"], p["lat"]) for p in t["points"]], MARGIN_M)
