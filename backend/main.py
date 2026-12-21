"""
FastAPI Backend for ZoneCompiler (South Africa V1).
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from backend.dms_rules import evaluate_dms_rules
from backend.gis_fetcher import load_fixtures
from backend.ifc_compiler import extract_metrics_from_ifc, generate_envelope_ifc
from backend.z3_solver_engine import check_building_compliance, solve_envelope

app = FastAPI(title="ZoneCompiler SA V1", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_INDEX = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


class TitleDeedOverride(BaseModel):
    clause_ref: Optional[str] = "Title Deed Restrictive Condition"
    max_height_m: Optional[float] = None
    street_building_line_m: Optional[float] = None
    common_building_line_m: Optional[float] = None
    single_dwelling_only: bool = False


class SolveRequest(BaseModel):
    parcel_id: str
    hpoz_override: Optional[bool] = None
    wetland_buffer_m: float = 0.0
    title_deed: Optional[TitleDeedOverride] = None


class AuditRequest(BaseModel):
    parcel_id: str
    proposed_height_m: float
    proposed_street_setback_m: float
    proposed_common_setback_m: float
    proposed_footprint_sqm: float
    proposed_gfa_sqm: float
    title_deed: Optional[TitleDeedOverride] = None


def _get_parcel(parcel_id: str) -> dict[str, Any]:
    for p in load_fixtures():
        if p["id"] == parcel_id or str(p["erf_number"]) == parcel_id:
            return p
    raise HTTPException(status_code=404, detail=f"Parcel '{parcel_id}' not found in fixtures.")


def _estimate_dims(area_sqm: float) -> tuple[float, float]:
    # Approximate clean rectangular plot proportions (width:depth ~ 1:1.35)
    a = max(50.0, float(area_sqm))
    w = round(math.sqrt(a / 1.35), 2)
    d = round(a / w, 2)
    return w, d


@app.get("/", response_class=HTMLResponse)
def serve_ui() -> HTMLResponse:
    if FRONTEND_INDEX.exists():
        return HTMLResponse(FRONTEND_INDEX.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>ZoneCompiler SA V1 API</h1><p>UI not built yet.</p>")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "zonecompiler-sa-v1"}


@app.get("/api/parcels")
def list_parcels() -> list[dict[str, Any]]:
    return load_fixtures()


@app.post("/api/solve")
def solve(req: SolveRequest) -> dict[str, Any]:
    parcel = _get_parcel(req.parcel_id)
    hpoz = parcel.get("hpoz", False) if req.hpoz_override is None else req.hpoz_override
    dms = evaluate_dms_rules(
        zone_code=parcel["zone_code"],
        erf_area_sqm=parcel["area_sqm"],
        hpoz=hpoz,
        hpoz_max_height_m=8.5 if hpoz else None,
        wetland_buffer_m=req.wetland_buffer_m,
    )
    w, d = _estimate_dims(parcel["area_sqm"])
    td = req.title_deed.model_dump() if req.title_deed else None
    solved = solve_envelope(dms, parcel_width_m=w, parcel_depth_m=d, title_deed_overrides=td)
    return {
        "parcel": parcel,
        "dms": dms,
        "solved": solved,
    }


@app.post("/api/audit")
def audit(req: AuditRequest) -> dict[str, Any]:
    parcel = _get_parcel(req.parcel_id)
    dms = evaluate_dms_rules(
        zone_code=parcel["zone_code"],
        erf_area_sqm=parcel["area_sqm"],
        hpoz=parcel.get("hpoz", False),
    )
    w, d = _estimate_dims(parcel["area_sqm"])
    td = req.title_deed.model_dump() if req.title_deed else None
    solved = solve_envelope(dms, parcel_width_m=w, parcel_depth_m=d, title_deed_overrides=td)
    report = check_building_compliance(
        solved,
        {
            "height_m": req.proposed_height_m,
            "street_setback_m": req.proposed_street_setback_m,
            "common_setback_m": req.proposed_common_setback_m,
            "footprint_sqm": req.proposed_footprint_sqm,
            "gfa_sqm": req.proposed_gfa_sqm,
        },
    )
    return {"parcel": parcel, "solved": solved, "audit": report}


@app.post("/api/export-ifc")
def export_ifc(req: SolveRequest) -> FileResponse:
    parcel = _get_parcel(req.parcel_id)
    hpoz = parcel.get("hpoz", False) if req.hpoz_override is None else req.hpoz_override
    dms = evaluate_dms_rules(
        zone_code=parcel["zone_code"],
        erf_area_sqm=parcel["area_sqm"],
        hpoz=hpoz,
        wetland_buffer_m=req.wetland_buffer_m,
    )
    w, d = _estimate_dims(parcel["area_sqm"])
    td = req.title_deed.model_dump() if req.title_deed else None
    solved = solve_envelope(dms, parcel_width_m=w, parcel_depth_m=d, title_deed_overrides=td)
    out_file = Path(tempfile.gettempdir()) / f"zonecompiler_erf_{parcel.get('erf_number', 'envelope')}.ifc"
    generate_envelope_ifc(parcel, solved, out_file)
    return FileResponse(
        path=str(out_file),
        filename=out_file.name,
        media_type="application/octet-stream",
    )


@app.post("/api/audit-ifc")
async def audit_ifc(parcel_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    parcel = _get_parcel(parcel_id)
    raw = await file.read()
    metrics = extract_metrics_from_ifc(raw)
    dms = evaluate_dms_rules(
        zone_code=parcel["zone_code"],
        erf_area_sqm=parcel["area_sqm"],
        hpoz=parcel.get("hpoz", False),
    )
    w, d = _estimate_dims(parcel["area_sqm"])
    solved = solve_envelope(dms, parcel_width_m=w, parcel_depth_m=d)
    report = check_building_compliance(solved, metrics)
    return {"parcel": parcel, "extracted_metrics": metrics, "audit": report}
