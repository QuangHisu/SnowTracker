"""
Unit tests for the SnowHeightTracker scoring module.

These tests verify that estimated ice risk categories
are converted into the expected numerical scores.
"""

from app.data_logic.scoring import calculate_ice_score, calculate_route_score


def test_low_ice_risk():
    """Verify that low ice risk receives the highest score."""

    assert calculate_ice_score("Low") == 100


def test_medium_ice_risk():
    """Verify that medium ice risk receives a moderate score."""

    assert calculate_ice_score("Medium") == 50


def test_high_ice_risk():
    """Verify that high ice risk receives the lowest score."""

    assert calculate_ice_score("High") == 0


def test_missing_ice_risk():
    """Verify that missing risk information has no score."""

    assert calculate_ice_score(None) is None


def test_invalid_ice_risk():
    """Verify that unsupported risk categories are rejected."""

    assert calculate_ice_score("Extreme") is None
    assert calculate_ice_score("low") is None
    assert calculate_ice_score(10) is None


def test_route_score():
    """
    Verify that the average ice score is calculated correctly.
    """

    segments = [
        {"ice_risk": "Low"},
        {"ice_risk": "Medium"},
        {"ice_risk": "High"}
    ]

    # Average: (100 + 50 + 0) / 3 = 50
    assert calculate_route_score(segments) == 50


def test_route_score_missing_data():
    """
    Verify that segments without ice risk data
    are excluded from the average.
    """

    segments = [
        {"ice_risk": "Low"},
        {"ice_risk": None},
        {"ice_risk": "Medium"}
    ]

    # Average: (100 + 50) / 2 = 75
    assert calculate_route_score(segments) == 75


def test_route_score_no_data():
    """
    Verify that routes without valid ice risk data
    do not receive a score.
    """

    assert calculate_route_score([]) is None
    assert calculate_route_score([
        {"ice_risk": None}
    ]) is None


def test_route_score_invalid_structure():
    """
    Verify that invalid route segment structures
    are rejected.
    """

    assert calculate_route_score(None) is None
    assert calculate_route_score("segments") is None
    assert calculate_route_score([10, 20]) is None
