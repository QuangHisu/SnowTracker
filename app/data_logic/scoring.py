"""
Winter condition scoring for SnowHeightTracker.

This module calculates preliminary winter condition scores
based on the estimated ice risk of street segments.

Higher scores indicate more favorable estimated conditions.
These scores do not guarantee road safety.
"""

from app.data_logic.data_validator import validate_ice_risk


def calculate_ice_score(ice_risk):
    """
    Convert an estimated ice risk category into a numerical score.

    Scoring rules:
        Low risk: 100 points
        Medium risk: 50 points
        High risk: 0 points

    Args:
        ice_risk: Estimated ice risk category.

    Returns:
        int: Score between 0 and 100.
        None: If the risk is missing or invalid.
    """

    # Reject missing or unsupported risk values.
    if ice_risk is None or not validate_ice_risk(ice_risk):
        return None

    # Assign scores according to the estimated ice risk.
    risk_scores = {
        "Low": 100,
        "Medium": 50,
        "High": 0
    }

    return risk_scores[ice_risk]


def calculate_route_score(analyzed_segments):
    """
    Calculate the average ice-condition score for a route.

    Only segments with recognized ice risk categories
    are included in the average.

    Args:
        analyzed_segments: List of analyzed street segments.

    Returns:
        float: Average score between 0 and 100.
        None: If no valid ice risk information is available
              or the input structure is invalid.
    """

    # Verify that the route segments are provided as a list.
    if not isinstance(analyzed_segments, list):
        return None

    # Store individual ice risk scores.
    scores = []

    # Analyze the ice risk score of each street segment.
    for segment in analyzed_segments:

        # Every segment must be represented as a dictionary.
        if not isinstance(segment, dict):
            return None

        # Calculate the individual segment's ice score.
        ice_score = calculate_ice_score(segment.get("ice_risk"))

        # Ignore segments with missing or unsupported ice risk.
        if ice_score is not None:
            scores.append(ice_score)

    # A route cannot receive a score without valid risk data.
    if not scores:
        return None

    # Calculate the average score of all scored segments.
    return sum(scores) / len(scores)
