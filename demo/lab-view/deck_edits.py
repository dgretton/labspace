"""Pure, attributed selection edits; original coordinates and raw labels survive."""

import hashlib
from copy import deepcopy

from restore_source import canonical, plain


def basis(groups):
    return hashlib.sha256(canonical(groups)).hexdigest()


def apply_edit(groups, request, sites, site_mode):
    ids = request.get("position_ids")
    if (
        not isinstance(ids, list)
        or not 1 <= len(ids) <= 128
        or not all(isinstance(k, str) and k in groups for k in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("Select 1..128 distinct current positions")
    if request.get("position_basis") != basis(groups):
        raise ValueError("Position selection changed; refresh before editing")
    operation = request.get("edit")
    target = request.get("target")
    allowed = (
        list(sites)
        if site_mode == "declared"
        else [f"placement-{i + 1}" for i in range(len(sites))]
    )
    if (
        operation not in ("relabel", "exclude")
        or (operation == "relabel" and target not in allowed)
        or (operation == "exclude" and target is not None)
    ):
        raise ValueError("Explicit declared site/placement or exclusion required")
    updated = deepcopy(groups)
    originals = {key: plain(groups[key]) for key in ids}
    for key in ids:
        if operation == "exclude":
            del updated[key]
        else:
            group = updated[key]
            field = "site" if site_mode == "declared" else "placement_id"
            group["interpretation"] = {
                "operation_id": request["operation_id"],
                "previous_operation_id": group.get("interpretation", {}).get(
                    "operation_id"
                ),
                "original_label": group.get("interpretation", {}).get(
                    "original_label", group.get(field)
                ),
                "field": field,
            }
            group[field] = target
    return updated, originals


def replay_edit(groups, event, sites, mode):
    updated, originals = apply_edit(groups, event["request"], sites, mode)
    if canonical(originals) != canonical(event["original_positions"]) or event[
        "selected_basis"
    ] != basis(updated):
        raise ValueError("Position action differs from verified original selection")
    return updated
