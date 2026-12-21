"""
Live City of Cape Town GIS Spatial Fetcher with Local Caching & Offline Fixtures.

Uses official public City of Cape Town ArcGIS REST MapServer endpoints:
- Land Parcels: https://citymaps.capetown.gov.za/agsext/rest/services/Theme_Based/Land_Parcel_Zonning/MapServer/0
- Zoning (DMS): https://citymaps.capetown.gov.za/agsext/rest/services/Theme_Based/Open_Data_Service_Zonning/MapServer/0
- Overlays:     https://citymaps.capetown.gov.za/agsext/rest/services/Theme_Based/Spatial_Planning/MapServer/32
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

PARCELS_URL = (
    "https://citymaps.capetown.gov.za/agsext/rest/services/"
    "Theme_Based/Land_Parcel_Zonning/MapServer/0/query"
)
ZONING_URL = (
    "https://citymaps.capetown.gov.za/agsext/rest/services/"
    "Theme_Based/Open_Data_Service_Zonning/MapServer/0/query"
)
OVERLAYS_URL = (
    "https://citymaps.capetown.gov.za/agsext/rest/services/"
    "Theme_Based/Spatial_Planning/MapServer/32/query"
)

FIXTURES_PATH = Path(__file__).resolve().parent.parent / "data" / "fixtures" / "cape_town_erven.json"
USER_AGENT = "ZoneCompiler-SA/1.0"


def _fetch_json(url: str, params: dict[str, Any], timeout: int = 20) -> dict[str, Any]:
    full_url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_zoning_samples(zone_codes: list[str], count_per_zone: int = 2) -> list[dict[str, Any]]:
    """Fetch real Cape Town erven matching specified DMS zone codes (e.g. SR1, GR2, GR4)."""
    results: list[dict[str, Any]] = []
    for code in zone_codes:
        data = _fetch_json(
            ZONING_URL,
            {
                "where": f"INT_ZONE_CODE = '{code}'",
                "outFields": "OBJECTID,SL_LAND_PRCL_KEY,SG26_CODE,INT_ZONE_CODE,INT_ZONE_DESC,SHAPE.STArea()",
                "resultRecordCount": count_per_zone,
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "geojson",
            },
        )
        for feat in data.get("features", []):
            props = feat.get("properties", {})
            sg26 = props.get("SG26_CODE")
            parcel_info = fetch_parcel_by_sg26(sg26) if sg26 else None
            results.append(
                {
                    "id": sg26 or f"{code}-{props.get('OBJECTID')}",
                    "sg26_code": sg26,
                    "zone_code": props.get("INT_ZONE_CODE", code),
                    "zone_desc": props.get("INT_ZONE_DESC", code),
                    "erf_number": (parcel_info or {}).get("erf_number") or str(props.get("SL_LAND_PRCL_KEY")),
                    "address": (parcel_info or {}).get("address") or f"SG26 {sg26}",
                    "suburb": (parcel_info or {}).get("suburb") or "CAPE TOWN",
                    "area_sqm": round(float(props.get("SHAPE.STArea()") or 0.0), 2),
                    "geometry": feat.get("geometry"),
                    "source": "live_coct_arcgis_rest",
                    "hpoz": False,
                    "wetland_buffer_m": 0.0,
                    "overlays": [],
                }
            )
    return results


def fetch_parcel_by_sg26(sg26_code: str) -> Optional[dict[str, Any]]:
    try:
        data = _fetch_json(
            PARCELS_URL,
            {
                "where": f"SG26_CODE = '{sg26_code}'",
                "outFields": "SG26_CODE,PRTY_NMBR,ADR_NO,STR_NAME,LU_STR_NAME_TYPE,OFC_SBRB_NAME,ZONING,SHAPE.STArea()",
                "resultRecordCount": 1,
                "returnGeometry": "false",
                "f": "json",
            },
        )
        feats = data.get("features", [])
        if not feats:
            return None
        a = feats[0].get("attributes", {})
        parts = [str(a.get("ADR_NO") or "").strip(), str(a.get("STR_NAME") or "").strip(), str(a.get("LU_STR_NAME_TYPE") or "").strip()]
        addr = " ".join(p for p in parts if p)
        return {
            "erf_number": str(a.get("PRTY_NMBR") or ""),
            "address": addr,
            "suburb": str(a.get("OFC_SBRB_NAME") or ""),
            "zoning_label": str(a.get("ZONING") or ""),
        }
    except Exception:
        return None


def load_fixtures() -> list[dict[str, Any]]:
    if FIXTURES_PATH.exists():
        return json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    return []


def build_and_save_fixtures() -> Path:
    """Fetch 5+ real Cape Town sample erven spanning SR1, GR2, GR4 and save as offline fixtures."""
    samples = fetch_zoning_samples(["SR1", "GR2", "GR4"], count_per_zone=2)
    # Mark one SR1 parcel as an HPOZ demonstration overlay case for testing precedence
    if samples:
        for s in samples:
            if s["zone_code"] == "SR1" and s["area_sqm"] > 200:
                s["hpoz"] = True
                s["overlays"].append(
                    {
                        "type": "HPOZ",
                        "name": "Heritage Protection Overlay Zone (Demo Flag)",
                        "citation": "CoCT MPBL 2015, Schedule 3, Item 162(1) — HPOZ Development Rules",
                        "max_height_override_m": 8.5,
                    }
                )
                break
    FIXTURES_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURES_PATH.write_text(json.dumps(samples, indent=2), encoding="utf-8")
    return FIXTURES_PATH


if __name__ == "__main__":
    path = build_and_save_fixtures()
    items = load_fixtures()
    print(f"Saved {len(items)} real Cape Town erven to {path}")
    for item in items:
        print(f" - Erf {item['erf_number']} ({item['suburb']}) | {item['zone_code']} | {item['area_sqm']} m² | HPOZ={item['hpoz']}")
