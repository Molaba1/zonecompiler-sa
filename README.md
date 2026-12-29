# ZoneCompiler SA (V1)

**South African Zoning & Legal Building Envelope Compiler for the City of Cape Town (MPBL 2015, Schedule 3: Development Management Scheme).**

Combines law-as-code statutory rules (**Catala**), constraint solving and conflict detection (**Z3**), 3D BIM envelope compilation (**IfcOpenShell**), and an interactive browser CAD viewer (**Three.js**) behind a **FastAPI** backend.

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Z3](https://img.shields.io/badge/SMT-Z3-555555?style=flat-square)
![IFC](https://img.shields.io/badge/BIM-IfcOpenShell-111417?style=flat-square)

---

## What It Covers (Public Statutory Law Only)

Encodes public municipal zoning rules from the **City of Cape Town Municipal Planning By-Law, 2015 (Schedule 3: DMS)** - no copyrighted SANS 10400 content:

- **Single Residential 1 (`SR1` / `R1`)** - Item 22 erf-area bands (`<=200`, `200-350`, `350-650`, `650-1000`, `1000-2000`, `>2000 m²`)
- **General Residential 2 (`GR2`) & 4 (`GR4`)** - Item 40 parameters
- **Heritage Protection Overlay Zone (`HPOZ`)** - Item 162 overrides
- **Wetland buffer** and **restrictive Title Deed override precedence** (detects conflicts between zoning rights and title deed conditions)

Every evaluated rule carries full clause provenance (`document`, `item`, `description`, `source_type`).

---

## Architecture

```mermaid
flowchart LR
    A["CoCT GIS ArcGIS REST\n+ Offline Fixtures"] --> B["DMS Rules Engine\n(catala/coct_dms.catala_en\n& backend/dms_rules.py)"]
    B --> C["Z3 Solver Engine\n(Envelope, Conflicts,\nCounterexamples)"]
    C --> D["IfcOpenShell Compiler\n(Generate & Audit .ifc)"]
    C --> E["FastAPI Backend\n& Three.js Viewer"]
```

### Repository Layout

- `catala/coct_dms.catala_en` - Catala law-as-code specification of CoCT MPBL 2015 Schedule 3
- `backend/dms_rules.py` - Deterministic Python mirror with per-parameter legal citations
- `backend/gis_fetcher.py` - City of Cape Town ArcGIS REST MapServer fetcher with offline fixture loader
- `backend/z3_solver_engine.py` - Z3 envelope solver, conflict detector, and compliance counterexample checker
- `backend/ifc_compiler.py` - Generates 3D legal envelope `.ifc` files and extracts metrics from uploaded `.ifc` models
- `backend/main.py` - FastAPI service serving the API and `frontend/index.html`
- `data/fixtures/cape_town_erven.json` - Local Cape Town parcel fixtures for offline testing
- `frontend/index.html` - Interactive Three.js 3D CAD viewer
- `tests/test_zonecompiler.py` - Pytest suite covering SR1 bands, GR2 vs title deed Z3 conflicts, compliance counterexamples, and IFC round-trip

---

## API Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the interactive Three.js CAD UI (`frontend/index.html`) |
| `GET` | `/api/health` | Health check (`{"status": "ok", "service": "zonecompiler-sa-v1"}`) |
| `GET` | `/api/parcels` | Lists bundled Cape Town parcel fixtures |
| `POST` | `/api/solve` | Evaluates DMS + overlays + title deed overrides and solves the legal 3D envelope with Z3 |
| `POST` | `/api/audit` | Checks proposed height, setbacks, footprint, and GFA against the solved envelope |
| `POST` | `/api/export-ifc` | Compiles and downloads the legal building envelope as an `.ifc` file |
| `POST` | `/api/audit-ifc` | Extracts metrics from an uploaded `.ifc` file and audits compliance |

---

## Running Locally

Install dependencies (`fastapi`, `uvicorn`, `pydantic`, `z3-solver`, `ifcopenshell`, `pytest`), then:

```bash
uvicorn backend.main:app --reload
```

Run the test suite:

```bash
pytest
```

Open `http://127.0.0.1:8000` in a browser for the interactive viewer.

---

## Disclaimer

For technical prototyping and educational exploration of public municipal zoning regulations. Always confirm formal building plans and title deed restrictions with a registered professional and the City of Cape Town.

## License

MIT License - see [LICENSE](LICENSE).
