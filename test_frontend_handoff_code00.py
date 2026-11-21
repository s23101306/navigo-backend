"""Guardrails for the staged Streamlit Code-00 handoff, without importing Streamlit.

The frontend owner's repository is separate; passing these tests does NOT mean
the published Streamlit website has been updated or browser-tested.
"""
import ast
from pathlib import Path

FRONTEND = (Path(__file__).parent / "frontend_handoff" /
            "code00_7symptoms" / "navigo_live.py")
SOURCE = FRONTEND.read_text(encoding="utf-8")


def test_frontend_handoff_compiles_and_preserves_existing_controls():
    tree = ast.parse(SOURCE, filename=str(FRONTEND))
    functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert {"render_result_cards", "is_general_outpatient_option",
            "group_facilities_on_page", "render_live_recommendations"} <= functions
    for phrase in ("General outpatient consultation available",
                   "提供一般門診診療服務", "Get Directions", "Google Maps",
                   "Show on Map", "Choose district/area", "No location",
                   "expected_district=origin.get('district')",
                   "api_call('/api/recommendations/query', payload)"):
        assert phrase in SOURCE


def test_frontend_handoff_general_options_require_backend_confirmation():
    tree = ast.parse(SOURCE)
    functions = [n for n in tree.body
                 if isinstance(n, ast.FunctionDef)
                 and n.name in {"is_general_outpatient_option", "group_facilities_on_page"}]
    assert len(functions) == 2
    namespace = {}
    exec(compile(ast.Module(body=functions, type_ignores=[]),
                 str(FRONTEND), "exec"), namespace)
    general = {
        "result_group": "GENERAL_OUTPATIENT_OPTIONS",
        "recommendation_evidence_level":
            "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED",
        "general_outpatient_symptom_ids": ["nasal_congestion"],
        "facility_id": "3502010365"
    }
    direct = {
        "result_group": "DEPARTMENT_MATCHES",
        "recommendation_evidence_level": "NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED",
        "general_outpatient_symptom_ids": [],
        "facility_id": "3502010477",
    }
    assert namespace["is_general_outpatient_option"](general) is True
    assert namespace["is_general_outpatient_option"](direct) is False
    assert [r["facility_id"] for r in
            namespace["group_facilities_on_page"]([general, direct])] == [
                "3502010477", "3502010365"]
