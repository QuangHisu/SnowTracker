"""Timezone-aware clock shared by domain policies and provider timestamps."""

from datetime import datetime, timezone


def now() -> datetime:
    return datetime.now(timezone.utc)
