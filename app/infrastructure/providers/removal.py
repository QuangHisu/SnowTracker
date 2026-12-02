import asyncio
import json
import time
from datetime import timedelta

import httpx
from shapely.affinity import scale
from shapely.geometry import shape
from shapely.strtree import STRtree

from app.config import Settings
from app.domain.clock import now
from app.domain.errors import ProviderError
from app.domain.geometry import X, Y
from app.domain.models import StreetSide

from .parsing import parse_github_snapshot, parse_time

STATUS = {
    0: "snowy",
    1: "done",
    2: "planned",
    3: "rescheduled",
    4: "pending",
    5: "in_progress",
    10: "clear_between",
}
PRIORITY = {
    "done": 0,
    "clear_between": 1,
    "in_progress": 2,
    "snowy": 3,
    "planned": 3,
    "rescheduled": 3,
    "pending": 3,
    "unknown": 4,
}


class RemovalProvider:
    """Read the public GitHub JSON feed; cache status records in RAM."""

    def __init__(self, s: Settings, client: httpx.AsyncClient):
        self.s, self.client = s, client
        self.lock = asyncio.Lock()
        self.state = {
            "rows": {},
            "last_attempt": None,
            "fetched_at": None,
            "generated_at": None,
            "rejected_rows": 0,
        }
        self.last_warning = None
        self.tree = None
        self.features = []
        self.groups = {}
        self.geometry_warning = None
        if s.geobase_path.exists():
            try:
                data = json.loads(s.geobase_path.read_text(encoding="utf-8"))
                for f in data["features"]:
                    p = f["properties"]
                    if p.get("COTE_RUE_ID") is None:
                        continue
                    g = shape(f["geometry"])
                    if g.is_empty or g.geom_type not in ("LineString", "MultiLineString"):
                        continue
                    geom = scale(g, xfact=X, yfact=Y, origin=(0, 0))
                    name = " ".join(str(p[k]) for k in ("TYPE_F", "NOM_VOIE") if p.get(k)) or None
                    self.features.append(
                        (str(p["COTE_RUE_ID"]), str(p.get("ID_TRC", p["COTE_RUE_ID"])), geom, name)
                    )
                self.tree = STRtree([f[2] for f in self.features]) if self.features else None
                for side, group, g, name in self.features:
                    self.groups.setdefault(group, []).append(side)
            except (ValueError, KeyError, TypeError, OSError):
                self.features = []
                self.tree = None
                self.geometry_warning = (
                    "Municipal geometry is invalid; run python -m app.cli.prepare_data."
                )

    @property
    def has_geometry(self) -> bool:
        return self.tree is not None

    async def refresh(self):
        async with self.lock:
            last = self.state["last_attempt"]
            if last is not None and time.monotonic() - last < self.s.github_refresh_seconds:
                return self.warning()
            self.state["last_attempt"] = time.monotonic()
            try:
                response = await self.client.get(
                    self.s.github_planif_url, headers={"Accept": "application/json"}
                )
                response.raise_for_status()
                generated, rows, rejected = parse_github_snapshot(response.json())
                previous = self.state["generated_at"]
                if previous is not None and generated < previous:
                    raise ProviderError("GitHub returned an older snapshot.")
                # Full snapshot replacement: vanished IDs and empty feeds erase old rows.
                self.state.update(
                    rows=rows, generated_at=generated, fetched_at=now(), rejected_rows=rejected
                )
                self.last_warning = None
            except (httpx.HTTPError, ValueError, TypeError, ProviderError):
                self.last_warning = (
                    "GitHub snow-removal feed is unavailable or invalid; "
                    "only a still-fresh cached snapshot can be used."
                )
            return self.warning()

    @property
    def fresh(self):
        generated, fetched = self.state["generated_at"], self.state["fetched_at"]
        limit = timedelta(minutes=self.s.planif_max_age_minutes)
        return bool(
            generated
            and fetched
            and timedelta(minutes=-5) <= now() - generated <= limit
            and timedelta(0) <= now() - fetched <= limit
        )

    def warning(self):
        messages = [self.last_warning] if self.last_warning else []
        if not self.fresh:
            messages.append(
                "GitHub snow-removal snapshot is unavailable or stale; loading statuses are unknown."
            )
        if self.state["generated_at"] is not None and not self.state["rows"]:
            messages.append(
                "GitHub snapshot contains no usable snow-removal records; empty does not mean cleared."
            )
        if self.state["rejected_rows"]:
            messages.append(
                f"Rejected {self.state['rejected_rows']} malformed GitHub snow-removal record(s)."
            )
        return " ".join(messages) or None

    def source_status(self):
        return {
            "mode": "live",
            "provider": "github",
            "url": self.s.github_planif_url,
            "generated_at": self.state["generated_at"],
            "fetched_at": self.state["fetched_at"],
            "record_count": len(self.state["rows"]),
            "rejected_rows": self.state["rejected_rows"],
            "fresh": self.fresh,
            "refresh_interval_seconds": self.s.github_refresh_seconds,
            "warning": self.warning(),
        }

    def details(self, point):
        result = {
            "street_name": None,
            "road_segment_id": None,
            "street_sides": [],
            "match_distance_m": None,
            "removal_status": "unknown",
            "removal_updated_at": None,
            "planned_at": None,
        }
        if self.tree is None:
            return result
        nearest = int(self.tree.nearest(point))
        _, group, geom, name = self.features[nearest]
        distance = geom.distance(point)
        if distance > 30:
            return result
        # Reject ambiguous parallel/crossing streets instead of assigning another road's status.
        for index in self.tree.query(point.buffer(distance + 3)):
            _, other_group, other_geom, _ = self.features[int(index)]
            if other_group != group and other_geom.distance(point) <= distance + 3:
                return result
        sides = []
        for side in self.groups[group]:
            row = self.state["rows"].get(side)
            updated = parse_time(row.get("updated_at")) if row else None
            usable = self.fresh and updated and timedelta(0) <= now() - updated <= timedelta(days=7)
            status = STATUS.get(row["status"], "unknown") if usable else "unknown"
            planned = status in ("planned", "rescheduled")
            sides.append(
                StreetSide(
                    cote_rue_id=side,
                    raw_status_code=row["status"] if row else None,
                    status=status,
                    updated_at=updated,
                    planned_start=parse_time(row.get("planned_at")) if planned else None,
                    planned_end=parse_time(row.get("planned_end")) if planned else None,
                )
            )
        worst = max(sides, key=lambda side: PRIORITY[side.status]) if sides else None
        result.update(
            street_name=name,
            road_segment_id=group,
            street_sides=sides,
            match_distance_m=round(distance, 1),
            removal_status=worst.status if worst else "unknown",
            removal_updated_at=worst.updated_at if worst else None,
            planned_at=worst.planned_start if worst else None,
        )
        return result

    def match(self, point):
        d = self.details(point)
        return d["removal_status"], d["removal_updated_at"], d["planned_at"]
