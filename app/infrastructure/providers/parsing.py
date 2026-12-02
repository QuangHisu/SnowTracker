from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.domain.clock import now
from app.domain.errors import ProviderError


def parse_time(value):
    if not value or str(value).lower() in ("null", "none"):
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.replace(tzinfo=ZoneInfo("America/Montreal")) if dt.tzinfo is None else dt
    except ValueError:
        return None


def parse_github_snapshot(payload):
    """Parse the repository's complete rolling seven-day snapshot, not SOAP deltas.

    The publisher uses datetime.now() on a GitHub-hosted Ubuntu runner (UTC)
    for generated_at. City row timestamps without offsets are Montréal time.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("planifications"), list):
        raise ProviderError("GitHub feed has an invalid planifications array.")
    value = payload.get("generated_at")
    if not isinstance(value, str):
        raise ProviderError("GitHub feed is missing its generation timestamp.")
    try:
        generated = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProviderError("GitHub feed has an invalid generation timestamp.") from exc
    if generated.tzinfo is None:
        generated = generated.replace(tzinfo=timezone.utc)
    if generated > now() + timedelta(minutes=5):
        raise ProviderError("GitHub feed generation timestamp is in the future.")
    rows, blocked, rejected = {}, set(), 0
    for item in payload["planifications"]:
        side = None
        try:
            if not isinstance(item, dict):
                raise ValueError()
            raw_id = item.get("cote_rue_id")
            if type(raw_id) is int and raw_id > 0:
                side = str(raw_id)
            elif (
                isinstance(raw_id, str)
                and raw_id.isascii()
                and raw_id.isdigit()
                and int(raw_id) > 0
            ):
                side = str(int(raw_id))
            else:
                raise ValueError()
            code = item.get("etat_deneig")
            if type(code) is not int:
                raise ValueError()
            updated = parse_time(item.get("date_maj"))
            if not isinstance(item.get("date_maj"), str) or updated is None:
                raise ValueError()
            # Replanning dates replace the original schedule for status 3.
            start_key, end_key = (
                ("date_deb_replanif", "date_fin_replanif")
                if code == 3
                else ("date_deb_planif", "date_fin_planif")
            )
            dates = {}
            for key in (start_key, end_key):
                value = item.get(key)
                dates[key] = parse_time(value)
                if value is not None and (not isinstance(value, str) or dates[key] is None):
                    raise ValueError()
            row = dict(
                status=code,
                updated_at=updated,
                planned_at=dates[start_key],
                planned_end=dates[end_key],
            )
            previous = rows.get(side)
            if previous and updated == previous["updated_at"] and row != previous:
                raise ValueError()
            if previous is None or updated > previous["updated_at"]:
                rows[side] = row
        except (ValueError, TypeError, OverflowError):
            rejected += 1
            if side is not None:
                blocked.add(side)
    # A malformed duplicate must not leave a misleading older record usable.
    for side in blocked:
        rows.pop(side, None)
    return generated, rows, rejected
