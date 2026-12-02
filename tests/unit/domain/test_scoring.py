from app.domain.analysis import exposure, ice_risk, summarize
from app.domain.models import Coordinate, Segment
from app.infrastructure.demo import weather


def test_completed_loading_reduces_score_but_never_zeros_depth():
    assert exposure(8, "done", "High") < exposure(8, "snowy", "High")
    assert exposure(8, "done", "High") > 0
    assert exposure(None, "done", "Low") is None
    assert exposure(8, "unknown", "High") is None
    assert exposure(8, "done", "Unknown") is None


def test_ice_heuristic_requires_temperature_and_handles_zero_snow():
    c = Coordinate(latitude=45.5, longitude=-73.6)
    w = weather(c)
    assert ice_risk(w) == "High"
    w.min_temp_c = -4
    w.max_temp_c = -2
    w.rain_mm = 0
    assert ice_risk(w) == "Moderate"
    w.snow_depth_cm = 0
    w.snowfall_cm = 0
    assert ice_risk(w) == "Low"
    w.min_temp_c = None
    assert ice_risk(w) == "Unknown"


def test_unknown_segments_do_not_look_clear_and_weighting_uses_length():
    c = Coordinate(latitude=45.5, longitude=-73.6)

    def segment(id, distance, score):
        return Segment(
            id=id,
            coordinates=[c, c],
            distance_m=distance,
            removal_status="done" if score is not None else "unknown",
            exposure_index=score,
            ice_risk="Low",
        )

    raw = {"summary": "Test", "coordinates": [c, c], "distance_m": 1000, "duration_seconds": 60}
    r = summarize(raw, [segment("1", 500, 10), segment("2", 500, None)], 0)
    assert r.snow_score is None and r.condition == "Data limited"
    r = summarize(raw, [segment("1", 900, 10), segment("2", 100, 80)], 0)
    assert r.snow_score == 17
