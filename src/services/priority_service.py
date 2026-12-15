"""
Priority Service
----------------
Calculates report urgency using deterministic business rules based on
waste category, hazard keywords, and location significance.
"""

from src.schemas import WasteCategory, ReportPriority

CRITICAL_KEYWORDS = {
    "overflowing", "drain", "blocked", "hospital", "chemical",
    "hazard", "fire", "toxic", "sewage", "flood", "maggots", "dead animal"
}

HIGH_KEYWORDS = {
    "school", "college", "gate", "road", "market", "entrance",
    "canteen", "main road", "bus stand", "station", "playground"
}


def calculate_priority(
    category: WasteCategory,
    description: str,
    location_name: str = ""
) -> ReportPriority:
    """
    Evaluates report urgency using rule-based scoring:
    1. Critical health/safety hazards or major blockages -> CRITICAL
    2. Hazardous/e-waste or high-traffic civic zones -> HIGH
    3. Normal outdoor plastic/organic waste -> MEDIUM
    4. Small localized dry waste (paper, minimal general) -> LOW
    """
    text_corpus = f"{description} {location_name}".lower()

    # Rule 1: Immediate environmental/health hazards
    if any(keyword in text_corpus for keyword in CRITICAL_KEYWORDS):
        return ReportPriority.CRITICAL

    # Rule 2: Hazardous materials inherently require high priority
    if category == WasteCategory.HAZARDOUS:
        return ReportPriority.CRITICAL

    if category == WasteCategory.ELECTRONIC:
        return ReportPriority.HIGH

    # Rule 3: High-traffic civic locations
    if any(keyword in text_corpus for keyword in HIGH_KEYWORDS):
        return ReportPriority.HIGH

    # Rule 4: Moderate common waste
    if category in (WasteCategory.PLASTIC, WasteCategory.ORGANIC, WasteCategory.METAL):
        return ReportPriority.MEDIUM

    # Rule 5: Low-risk dry paper or general items
    if category == WasteCategory.PAPER:
        return ReportPriority.LOW

    return ReportPriority.MEDIUM
