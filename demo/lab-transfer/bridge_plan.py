"""Small declaration validator; no hardware or numerical dependencies."""


def validate_plan(value):
    if not isinstance(value, dict) or value.get("format") != "labspace-bridge-plan-v1":
        raise ValueError("Expected labspace-bridge-plan-v1")
    placements = value.get("placements")
    if not isinstance(placements, list) or not 1 <= len(placements) <= 20:
        raise ValueError("Declare 1–20 placements")
    ids = set()
    for row in placements:
        if not isinstance(row, dict):
            raise TypeError("Placement object required")
        for key in ["id", "site_id", "label", "occupancy", "orientation"]:
            text = row.get(key)
            if not isinstance(text, str) or not text.strip() or len(text) > 160:
                raise ValueError(f"Declare placement {key}")
        if row["id"] in ids:
            raise ValueError("Duplicate placement ID")
        ids.add(row["id"])
        for key, low, high in [("track", 1, 100), ("grid_index", 0, 4)]:
            if (
                key not in row
                or row[key] is not None
                and (type(row[key]) is not int or not low <= row[key] <= high)
            ):
                raise ValueError(f"Invalid {key}; use null if unverified")
    return value
