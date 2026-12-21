from pathlib import Path
import tempfile

from backend.dms_rules import evaluate_dms_rules
from backend.gis_fetcher import load_fixtures
from backend.ifc_compiler import extract_metrics_from_ifc, generate_envelope_ifc
from backend.z3_solver_engine import check_building_compliance, solve_envelope


def test_dms_sr1_erf_bands():
    r_small = evaluate_dms_rules("SR1", 180.0)
    m_small = {r["parameter"]: r["value"] for r in r_small["rules"]}
    assert m_small["street_building_line_m"] == 1.0
    assert m_small["max_roof_height_m"] == 10.0

    r_mid = evaluate_dms_rules("SR1", 500.0)
    m_mid = {r["parameter"]: r["value"] for r in r_mid["rules"]}
    assert m_mid["street_building_line_m"] == 3.5
    assert m_mid["max_coverage_pct"] == 75.0

    r_large = evaluate_dms_rules("SR1", 2500.0)
    m_large = {r["parameter"]: r["value"] for r in r_large["rules"]}
    assert m_large["street_building_line_m"] == 6.0
    assert m_large["common_building_line_m"] == 6.0
    assert m_large["max_roof_height_m"] == 11.0


def test_z3_conflict_detection_gr2_vs_title_deed():
    dms = evaluate_dms_rules("GR2", 500.0)
    solved = solve_envelope(
        dms,
        parcel_width_m=20.0,
        parcel_depth_m=25.0,
        title_deed_overrides={
            "clause_ref": "Title Deed T999/2020 Cond. B",
            "max_height_m": 8.0,
            "single_dwelling_only": True,
        },
    )
    assert solved["status"] == "sat"
    assert solved["envelope"]["max_height_m"] == 8.0
    assert len(solved["conflicts"]) == 2
    assert any(c["parameter"] == "max_roof_height_m" for c in solved["conflicts"])
    assert any(c["parameter"] == "land_use" for c in solved["conflicts"])


def test_z3_compliance_counterexample():
    dms = evaluate_dms_rules("SR1", 500.0)
    solved = solve_envelope(dms, parcel_width_m=20.0, parcel_depth_m=25.0)
    report = check_building_compliance(
        solved,
        {"height_m": 12.5, "street_setback_m": 2.0},
    )
    assert report["compliant"] is False
    params = {v["parameter"] for v in report["violations"]}
    assert "height_m" in params
    assert "street_setback_m" in params


def test_ifc_generation_and_roundtrip():
    dms = evaluate_dms_rules("GR2", 494.32)
    solved = solve_envelope(dms, parcel_width_m=19.1, parcel_depth_m=25.9)
    parcel = {"erf_number": "4790", "suburb": "KOMMETJIE", "zone_code": "GR2", "sg26_code": "C0160028000047900000000000"}
    with tempfile.TemporaryDirectory() as tmpdir:
        out = generate_envelope_ifc(parcel, solved, Path(tmpdir) / "test.ifc")
        assert out.exists()
        assert out.stat().st_size > 1000
        metrics = extract_metrics_from_ifc(out.read_bytes())
        assert metrics["height_m"] == solved["envelope"]["max_height_m"]


def test_offline_cape_town_fixtures():
    fixtures = load_fixtures()
    assert len(fixtures) >= 4
    assert any(f["zone_code"] == "GR2" for f in fixtures)
    assert any(f["zone_code"] == "GR4" for f in fixtures)
