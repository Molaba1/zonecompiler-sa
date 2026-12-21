"""
City of Cape Town MPBL 2015 — Development Management Scheme (Schedule 3)
Deterministic Python mirror of catala/coct_dms.catala_en with full clause provenance.

Public statutory law only (no copyrighted SANS 10400 content).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Optional


@dataclass(frozen=True)
class ProvenanceRule:
    parameter: str
    value: float
    unit: str
    document: str
    item: str
    description: str
    source_type: str = "statutory_dms"  # statutory_dms | overlay_hpoz | environmental | title_deed


def evaluate_dms_rules(
    zone_code: str,
    erf_area_sqm: float,
    hpoz: bool = False,
    hpoz_max_height_m: Optional[float] = None,
    wetland_buffer_m: float = 0.0,
) -> dict[str, Any]:
    """
    Evaluate City of Cape Town DMS statutory parameters for SR1, GR2, and GR4.
    Returns both numeric values and per-parameter legal citations.
    """
    z = (zone_code or "SR1").upper().strip()
    doc = "City of Cape Town Municipal Planning By-Law, 2015 (Schedule 3: DMS)"
    rules: list[ProvenanceRule] = []

    if z == "SR1":
        if erf_area_sqm <= 200:
            band = "≤200 m²"
            ff, cov, max_fs = 1.0, 100.0, erf_area_sqm * 1.0
            wp_h, roof_h = 8.0, 10.0
            street_bl, common_bl = 1.0, 0.0
        elif erf_area_sqm <= 350:
            band = ">200 m² to 350 m²"
            ff, cov, max_fs = 1.0, 75.0, erf_area_sqm * 1.0
            wp_h, roof_h = 8.0, 10.0
            street_bl, common_bl = 1.5, 0.0
        elif erf_area_sqm <= 650:
            band = ">350 m² to 650 m²"
            ff, cov, max_fs = 1.0, 75.0, erf_area_sqm * 1.0
            wp_h, roof_h = 8.0, 10.0
            street_bl, common_bl = 3.5, 0.0
        elif erf_area_sqm <= 1000:
            band = ">650 m² to 1 000 m²"
            ff, cov, max_fs = 1.0, 100.0, 1500.0
            wp_h, roof_h = 9.0, 11.0
            street_bl, common_bl = 3.5, 3.0
        elif erf_area_sqm <= 2000:
            band = ">1 000 m² to 2 000 m²"
            ff, cov, max_fs = 1.0, 100.0, 1500.0
            wp_h, roof_h = 9.0, 11.0
            street_bl, common_bl = 4.5, 3.0
        else:
            band = ">2 000 m²"
            ff, cov, max_fs = 1.0, 100.0, 1500.0
            wp_h, roof_h = 9.0, 11.0
            street_bl, common_bl = 6.0, 6.0

        item = "DMS Item 22"
        rules.extend(
            [
                ProvenanceRule("floor_factor", ff, "ratio", doc, f"{item}(a)", f"Floor factor for SR1 ({band})"),
                ProvenanceRule("max_floor_space_sqm", round(max_fs, 2), "m²", doc, f"{item}(a)", f"Maximum floor space for SR1 ({band})"),
                ProvenanceRule("max_coverage_pct", cov, "%", doc, f"{item}(b)", f"Maximum coverage for SR1 ({band})"),
                ProvenanceRule("max_wallplate_height_m", wp_h, "m", doc, f"{item}(c)(i)", f"Maximum height to wall-plate above EGL for SR1 ({band})"),
                ProvenanceRule("max_roof_height_m", roof_h, "m", doc, f"{item}(c)(i)", f"Maximum height to top of roof above EGL for SR1 ({band})"),
                ProvenanceRule("common_within_3m_height_cap_m", 4.0, "m", doc, f"{item}(c)(ii)", "Height limited to 4.0m within 3.0m of common boundary (outside first 12m street zone)"),
                ProvenanceRule("street_building_line_m", street_bl, "m", doc, f"{item}(d)", f"Street boundary building line for SR1 ({band})"),
                ProvenanceRule("common_building_line_m", common_bl, "m", doc, f"{item}(d)", f"Common boundary building line for SR1 ({band})"),
            ]
        )
    elif z == "GR2":
        item = "DMS Item 40"
        ff, cov, max_fs = 1.0, 60.0, erf_area_sqm * 1.0
        wp_h, roof_h = 15.0, 15.0
        street_bl, common_bl = 4.5, 4.5
        rules.extend(
            [
                ProvenanceRule("floor_factor", ff, "ratio", doc, f"{item}(a)", "Floor factor for General Residential 2 (GR2)"),
                ProvenanceRule("max_floor_space_sqm", round(max_fs, 2), "m²", doc, f"{item}(a)", "Maximum floor space (GFA) for GR2"),
                ProvenanceRule("max_coverage_pct", cov, "%", doc, f"{item}(b)", "Maximum coverage for GR2"),
                ProvenanceRule("max_wallplate_height_m", wp_h, "m", doc, f"{item}(c)", "Maximum height to top of roof for GR2"),
                ProvenanceRule("max_roof_height_m", roof_h, "m", doc, f"{item}(c)", "Maximum height to top of roof for GR2"),
                ProvenanceRule("common_within_3m_height_cap_m", 4.5, "m", doc, f"{item}(e)", "Height restriction near common boundary for GR2"),
                ProvenanceRule("street_building_line_m", street_bl, "m", doc, f"{item}(d)", "Street boundary building line for GR2"),
                ProvenanceRule("common_building_line_m", common_bl, "m", doc, f"{item}(e)", "Common boundary building line for GR2"),
            ]
        )
    elif z == "GR4":
        item = "DMS Item 40"
        ff, cov, max_fs = 1.5, 60.0, erf_area_sqm * 1.5
        wp_h, roof_h = 24.0, 24.0
        street_bl, common_bl = 4.5, 4.5
        rules.extend(
            [
                ProvenanceRule("floor_factor", ff, "ratio", doc, f"{item}(a)", "Floor factor for General Residential 4 (GR4)"),
                ProvenanceRule("max_floor_space_sqm", round(max_fs, 2), "m²", doc, f"{item}(a)", "Maximum floor space (GFA) for GR4"),
                ProvenanceRule("max_coverage_pct", cov, "%", doc, f"{item}(b)", "Maximum coverage for GR4"),
                ProvenanceRule("max_wallplate_height_m", wp_h, "m", doc, f"{item}(c)", "Maximum height to top of roof for GR4"),
                ProvenanceRule("max_roof_height_m", roof_h, "m", doc, f"{item}(c)", "Maximum height to top of roof for GR4"),
                ProvenanceRule("common_within_3m_height_cap_m", 4.5, "m", doc, f"{item}(e)", "Height restriction near common boundary for GR4"),
                ProvenanceRule("street_building_line_m", street_bl, "m", doc, f"{item}(d)", "Street boundary building line for GR4"),
                ProvenanceRule("common_building_line_m", common_bl, "m", doc, f"{item}(e)", "Common boundary building line for GR4"),
            ]
        )
    else:
        raise ValueError(f"Unsupported zone code for V1 vertical slice: {z}. Supported: SR1, GR2, GR4.")

    if hpoz:
        cap = hpoz_max_height_m if hpoz_max_height_m is not None else 8.5
        rules.append(
            ProvenanceRule(
                "hpoz_max_height_m",
                cap,
                "m",
                doc,
                "DMS Item 162(1)",
                "Heritage Protection Overlay Zone (HPOZ) height conservation cap",
                source_type="overlay_hpoz",
            )
        )

    if wetland_buffer_m and wetland_buffer_m > 0:
        rules.append(
            ProvenanceRule(
                "wetland_buffer_m",
                wetland_buffer_m,
                "m",
                "SANBI NWM5 / NEMA Environmental Buffer",
                "Wetland Setback Buffer",
                "Minimum ecological setback from delineated wetland boundary",
                source_type="environmental",
            )
        )

    return {
        "zone_code": z,
        "erf_area_sqm": erf_area_sqm,
        "rules": [asdict(r) for r in rules],
    }
