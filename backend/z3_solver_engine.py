"""
Z3 Formal Constraint & Contradiction Engine for ZoneCompiler SA V1.

Ingests:
- Statutory CoCT DMS rules (with exact legal citations)
- Spatial overlay flags (HPOZ, wetland buffer)
- Optional user-supplied Title Deed / HOA restrictive overrides

Uses Z3 to:
1. Detect direct conflicts between municipal zoning and Title Deed / overlay restrictions.
2. Solve the exact binding maximum legal envelope parameters.
3. Audit a proposed building model (footprint, height, setbacks, GFA) and produce
   exact mathematical counterexamples citing the violated clause.
"""

from __future__ import annotations

from typing import Any, Optional
import z3


def _r(val: float) -> z3.RatNumRef:
    return z3.Q(round(float(val) * 1000), 1000)


def solve_envelope(
    dms_result: dict[str, Any],
    parcel_width_m: float = 20.0,
    parcel_depth_m: float = 25.0,
    title_deed_overrides: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    rules_map = {r["parameter"]: r for r in dms_result["rules"]}
    area = float(dms_result["erf_area_sqm"])
    td = title_deed_overrides or {}

    conflicts: list[dict[str, Any]] = []
    binding_constraints: dict[str, dict[str, Any]] = {}

    # Base statutory values
    stat_roof_h = rules_map["max_roof_height_m"]["value"]
    stat_wp_h = rules_map["max_wallplate_height_m"]["value"]
    stat_cov_pct = rules_map["max_coverage_pct"]["value"]
    stat_fs = rules_map["max_floor_space_sqm"]["value"]
    stat_street_bl = rules_map["street_building_line_m"]["value"]
    stat_common_bl = rules_map["common_building_line_m"]["value"]

    # Track Z3 variables for feasible legal bounds
    opt = z3.Optimize()
    height = z3.Real("max_height_m")
    street_bl = z3.Real("street_setback_m")
    common_bl = z3.Real("common_setback_m")
    coverage_area = z3.Real("max_footprint_sqm")
    gfa = z3.Real("max_gfa_sqm")

    opt.add(height >= 0, street_bl >= 0, common_bl >= 0, coverage_area >= 0, gfa >= 0)

    # Statutory constraints
    opt.add(height <= _r(stat_roof_h))
    opt.add(street_bl >= _r(stat_street_bl))
    opt.add(common_bl >= _r(stat_common_bl))
    opt.add(coverage_area <= _r(area * (stat_cov_pct / 100.0)))
    opt.add(gfa <= _r(stat_fs))

    # Default binding sources
    binding_constraints["max_roof_height_m"] = {
        "value": stat_roof_h,
        "citation": f"{rules_map['max_roof_height_m']['document']} — {rules_map['max_roof_height_m']['item']}",
        "source_type": "statutory_dms",
    }
    binding_constraints["max_wallplate_height_m"] = {
        "value": stat_wp_h,
        "citation": f"{rules_map['max_wallplate_height_m']['document']} — {rules_map['max_wallplate_height_m']['item']}",
        "source_type": "statutory_dms",
    }
    binding_constraints["street_building_line_m"] = {
        "value": stat_street_bl,
        "citation": f"{rules_map['street_building_line_m']['document']} — {rules_map['street_building_line_m']['item']}",
        "source_type": "statutory_dms",
    }
    binding_constraints["common_building_line_m"] = {
        "value": stat_common_bl,
        "citation": f"{rules_map['common_building_line_m']['document']} — {rules_map['common_building_line_m']['item']}",
        "source_type": "statutory_dms",
    }
    binding_constraints["max_coverage_pct"] = {
        "value": stat_cov_pct,
        "citation": f"{rules_map['max_coverage_pct']['document']} — {rules_map['max_coverage_pct']['item']}",
        "source_type": "statutory_dms",
    }
    binding_constraints["max_floor_space_sqm"] = {
        "value": stat_fs,
        "citation": f"{rules_map['max_floor_space_sqm']['document']} — {rules_map['max_floor_space_sqm']['item']}",
        "source_type": "statutory_dms",
    }

    # HPOZ overlay precedence
    if "hpoz_max_height_m" in rules_map:
        hpoz_h = rules_map["hpoz_max_height_m"]["value"]
        opt.add(height <= _r(hpoz_h))
        if hpoz_h < stat_roof_h:
            conflicts.append(
                {
                    "parameter": "max_roof_height_m",
                    "severity": "override",
                    "message": (
                        f"HPOZ overlay restricts height to {hpoz_h:.1f}m, overriding "
                        f"base {dms_result['zone_code']} limit of {stat_roof_h:.1f}m."
                    ),
                    "municipal_value": stat_roof_h,
                    "override_value": hpoz_h,
                    "winning_source": "overlay_hpoz",
                    "citation": rules_map["hpoz_max_height_m"]["item"],
                }
            )
            binding_constraints["max_roof_height_m"] = {
                "value": hpoz_h,
                "citation": f"{rules_map['hpoz_max_height_m']['document']} — {rules_map['hpoz_max_height_m']['item']}",
                "source_type": "overlay_hpoz",
            }

    # Title Deed / HOA overrides (restrictive conditions take precedence over municipal rights)
    td_clause = td.get("clause_ref") or "Title Deed Restrictive Condition"

    if td.get("max_height_m") is not None:
        td_h = float(td["max_height_m"])
        opt.add(height <= _r(td_h))
        current_h = binding_constraints["max_roof_height_m"]["value"]
        if td_h < current_h:
            conflicts.append(
                {
                    "parameter": "max_roof_height_m",
                    "severity": "conflict",
                    "message": (
                        f"CONFLICT: {td_clause} restricts height to {td_h:.1f}m, "
                        f"which overrides municipal/overlay allowance of {current_h:.1f}m."
                    ),
                    "municipal_value": current_h,
                    "override_value": td_h,
                    "winning_source": "title_deed",
                    "citation": td_clause,
                }
            )
            binding_constraints["max_roof_height_m"] = {
                "value": td_h,
                "citation": td_clause,
                "source_type": "title_deed",
            }

    if td.get("street_building_line_m") is not None:
        td_s = float(td["street_building_line_m"])
        opt.add(street_bl >= _r(td_s))
        if td_s > stat_street_bl:
            conflicts.append(
                {
                    "parameter": "street_building_line_m",
                    "severity": "conflict",
                    "message": (
                        f"CONFLICT: {td_clause} requires {td_s:.1f}m street setback, "
                        f"stricter than municipal {stat_street_bl:.1f}m."
                    ),
                    "municipal_value": stat_street_bl,
                    "override_value": td_s,
                    "winning_source": "title_deed",
                    "citation": td_clause,
                }
            )
            binding_constraints["street_building_line_m"] = {
                "value": td_s,
                "citation": td_clause,
                "source_type": "title_deed",
            }

    if td.get("common_building_line_m") is not None:
        td_c = float(td["common_building_line_m"])
        opt.add(common_bl >= _r(td_c))
        if td_c > stat_common_bl:
            conflicts.append(
                {
                    "parameter": "common_building_line_m",
                    "severity": "conflict",
                    "message": (
                        f"CONFLICT: {td_clause} requires {td_c:.1f}m common boundary setback, "
                        f"stricter than municipal {stat_common_bl:.1f}m."
                    ),
                    "municipal_value": stat_common_bl,
                    "override_value": td_c,
                    "winning_source": "title_deed",
                    "citation": td_clause,
                }
            )
            binding_constraints["common_building_line_m"] = {
                "value": td_c,
                "citation": td_clause,
                "source_type": "title_deed",
            }

    if td.get("single_dwelling_only") and dms_result["zone_code"] in ("GR2", "GR4"):
        conflicts.append(
            {
                "parameter": "land_use",
                "severity": "conflict",
                "message": (
                    f"CONFLICT: {td_clause} limits land use to Single Dwelling Only, "
                    f"conflicting with {dms_result['zone_code']} General Residential zoning rights."
                ),
                "municipal_value": dms_result["zone_code"],
                "override_value": "Single Dwelling Only",
                "winning_source": "title_deed",
                "citation": td_clause,
            }
        )

    # Optimize to find maximum feasible envelope values
    opt.maximize(height)
    opt.minimize(street_bl)
    opt.minimize(common_bl)
    opt.maximize(coverage_area)
    opt.maximize(gfa)

    status = opt.check()
    if status != z3.sat:
        return {"status": "unsat", "conflicts": conflicts, "binding_constraints": binding_constraints}

    m = opt.model()

    def _to_float(var: z3.ArithRef) -> float:
        val = m.eval(var, model_completion=True)
        return round(float(val.numerator_as_long()) / float(val.denominator_as_long()), 2)

    solved_street = _to_float(street_bl)
    solved_common = _to_float(common_bl)
    solved_height = _to_float(height)
    solved_footprint = _to_float(coverage_area)
    solved_gfa = _to_float(gfa)

    # Effective buildable box width/depth after setbacks
    buildable_w = max(0.0, round(parcel_width_m - 2.0 * solved_common, 2))
    buildable_d = max(0.0, round(parcel_depth_m - solved_street - solved_common, 2))
    geometric_area = round(buildable_w * buildable_d, 2)

    return {
        "status": "sat",
        "solver": f"z3-solver {z3.get_version_string()}",
        "envelope": {
            "parcel_width_m": round(parcel_width_m, 2),
            "parcel_depth_m": round(parcel_depth_m, 2),
            "buildable_width_m": buildable_w,
            "buildable_depth_m": buildable_d,
            "street_setback_m": solved_street,
            "common_setback_m": solved_common,
            "max_height_m": solved_height,
            "max_footprint_sqm": min(solved_footprint, geometric_area) if geometric_area > 0 else solved_footprint,
            "coverage_cap_sqm": solved_footprint,
            "max_gfa_sqm": solved_gfa,
        },
        "binding_constraints": binding_constraints,
        "conflicts": conflicts,
    }


def check_building_compliance(
    solved: dict[str, Any],
    proposed: dict[str, float],
) -> dict[str, Any]:
    """
    Use Z3 to verify a proposed building against solved legal envelope bounds
    and return exact mathematical counterexamples for every violation.
    """
    env = solved["envelope"]
    bc = solved["binding_constraints"]
    violations: list[dict[str, Any]] = []

    checks = [
        (
            "height_m",
            "max_height_m",
            "le",
            "max_roof_height_m",
            "Building height",
            "m",
        ),
        (
            "street_setback_m",
            "street_setback_m",
            "ge",
            "street_building_line_m",
            "Street boundary setback",
            "m",
        ),
        (
            "common_setback_m",
            "common_setback_m",
            "ge",
            "common_building_line_m",
            "Common boundary setback",
            "m",
        ),
        (
            "footprint_sqm",
            "coverage_cap_sqm",
            "le",
            "max_coverage_pct",
            "Building footprint coverage",
            "m²",
        ),
        (
            "gfa_sqm",
            "max_gfa_sqm",
            "le",
            "max_floor_space_sqm",
            "Total gross floor area (bulk)",
            "m²",
        ),
    ]

    for prop_key, bound_key, op, bc_key, label, unit in checks:
        if prop_key not in proposed:
            continue
        p_val = float(proposed[prop_key])
        b_val = float(env[bound_key])
        s = z3.Solver()
        pv = z3.Real(prop_key)
        s.add(pv == _r(p_val))
        if op == "le":
            s.add(pv <= _r(b_val))
        else:
            s.add(pv >= _r(b_val))
        if s.check() == z3.unsat:
            diff = round(abs(p_val - b_val), 2)
            cite = bc.get(bc_key, {}).get("citation", "CoCT DMS")
            violations.append(
                {
                    "parameter": prop_key,
                    "label": label,
                    "proposed_value": p_val,
                    "legal_limit": b_val,
                    "delta": diff,
                    "unit": unit,
                    "citation": cite,
                    "message": (
                        f"{label} violates limit by {diff:.2f} {unit}: "
                        f"proposed {p_val:.2f} {unit} vs allowed {b_val:.2f} {unit} ({cite})."
                    ),
                }
            )

    return {
        "compliant": len(violations) == 0,
        "violations": violations,
    }
