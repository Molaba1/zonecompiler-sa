"""
IfcOpenShell 3D OpenBIM Envelope Compiler & Compliance Auditor.

Generates a valid IFC4 file containing:
- IfcProject / IfcSite / IfcBuilding
- An extruded IfcBuildingElementProxy representing the maximum legal building envelope
- Attached IfcPropertySet ("Pset_ZoneCompiler_LegalProvenance") with exact statutory / Title Deed citations

Also supports auditing an uploaded .ifc file to extract its bounding box height & footprint.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.api


def generate_envelope_ifc(
    parcel: dict[str, Any],
    solved: dict[str, Any],
    output_path: str | Path,
) -> Path:
    env = solved["envelope"]
    bc = solved["binding_constraints"]

    w = max(1.0, float(env["buildable_width_m"]))
    d = max(1.0, float(env["buildable_depth_m"]))
    h = max(1.0, float(env["max_height_m"]))

    model = ifcopenshell.api.run("project.create_file", version="IFC4")
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject", name="ZoneCompiler SA V1")
    ifcopenshell.api.run("unit.assign_unit", model)

    context = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    body = ifcopenshell.api.run(
        "context.add_context",
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=context,
    )

    site = ifcopenshell.api.run(
        "root.create_entity",
        model,
        ifc_class="IfcSite",
        name=f"Erf {parcel.get('erf_number', 'Unknown')} - {parcel.get('suburb', 'Cape Town')}",
    )
    building = ifcopenshell.api.run(
        "root.create_entity",
        model,
        ifc_class="IfcBuilding",
        name=f"Legal Envelope ({parcel.get('zone_code', 'SR1')})",
    )
    storey = ifcopenshell.api.run(
        "root.create_entity",
        model,
        ifc_class="IfcBuildingStorey",
        name="Ground Level (EGL)",
    )

    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=project, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=site, products=[building])
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=building, products=[storey])

    envelope_elem = ifcopenshell.api.run(
        "root.create_entity",
        model,
        ifc_class="IfcBuildingElementProxy",
        name=f"Max Allowable Envelope - Erf {parcel.get('erf_number', '')}",
    )
    ifcopenshell.api.run("spatial.assign_container", model, relating_structure=storey, products=[envelope_elem])

    # Create simple extruded rectangle geometry in meters
    points = [(-w / 2.0, -d / 2.0), (w / 2.0, -d / 2.0), (w / 2.0, d / 2.0), (-w / 2.0, d / 2.0)]
    profile = model.create_entity(
        "IfcArbitraryClosedProfileDef",
        ProfileType="AREA",
        OuterCurve=model.create_entity(
            "IfcPolyline",
            Points=[model.create_entity("IfcCartesianPoint", Coordinates=(float(x), float(y))) for x, y in points]
            + [model.create_entity("IfcCartesianPoint", Coordinates=(float(points[0][0]), float(points[0][1])))],
        ),
    )
    solid = model.create_entity(
        "IfcExtrudedAreaSolid",
        SweptArea=profile,
        ExtrudedDirection=model.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
        Depth=float(h),
    )
    rep = model.create_entity(
        "IfcShapeRepresentation",
        ContextOfItems=body,
        RepresentationIdentifier="Body",
        RepresentationType="SweptSolid",
        Items=[solid],
    )
    envelope_elem.Representation = model.create_entity("IfcProductDefinitionShape", Representations=[rep])

    # Attach legal provenance property set
    pset = ifcopenshell.api.run("pset.add_pset", model, product=envelope_elem, name="Pset_ZoneCompiler_LegalProvenance")
    ifcopenshell.api.run(
        "pset.edit_pset",
        model,
        pset=pset,
        properties={
            "ZoneCode": str(parcel.get("zone_code", "")),
            "SG26Code": str(parcel.get("sg26_code", "")),
            "MaxHeight_m": float(h),
            "HeightCitation": str(bc.get("max_roof_height_m", {}).get("citation", "")),
            "StreetSetback_m": float(env["street_setback_m"]),
            "StreetSetbackCitation": str(bc.get("street_building_line_m", {}).get("citation", "")),
            "CommonSetback_m": float(env["common_setback_m"]),
            "CommonSetbackCitation": str(bc.get("common_building_line_m", {}).get("citation", "")),
            "MaxGFA_sqm": float(env["max_gfa_sqm"]),
            "MaxFootprint_sqm": float(env["coverage_cap_sqm"]),
            "ConflictCount": len(solved.get("conflicts", [])),
        },
    )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    model.write(str(out))
    return out


def extract_metrics_from_ifc(ifc_bytes: bytes) -> dict[str, float]:
    """Extract height, footprint estimate, and metadata from an uploaded .ifc file."""
    with tempfile.NamedTemporaryFile(suffix=".ifc", delete=False) as tmp:
        tmp.write(ifc_bytes)
        tmp_path = Path(tmp.name)
    try:
        model = ifcopenshell.open(str(tmp_path))
        max_depth = 0.0
        max_area = 0.0
        for solid in model.by_type("IfcExtrudedAreaSolid"):
            depth = float(getattr(solid, "Depth", 0.0) or 0.0)
            if depth > max_depth:
                max_depth = depth
            area = 0.0
            prof = getattr(solid, "SweptArea", None)
            if prof and prof.is_a("IfcRectangleProfileDef"):
                area = float(prof.XDim or 0.0) * float(prof.YDim or 0.0)
            elif prof and prof.is_a("IfcArbitraryClosedProfileDef"):
                curve = getattr(prof, "OuterCurve", None)
                if curve and curve.is_a("IfcPolyline"):
                    pts = [(float(p.Coordinates[0]), float(p.Coordinates[1])) for p in curve.Points]
                    # Shoelace formula
                    area = 0.5 * abs(sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1)))
            if area > max_area:
                max_area = area
        return {
            "height_m": round(max_depth, 2),
            "footprint_sqm": round(max_area, 2),
            "gfa_sqm": round(max_area * max(1.0, max_depth / 3.0), 2) if max_area > 0 else 0.0,
        }
    finally:
        tmp_path.unlink(missing_ok=True)
