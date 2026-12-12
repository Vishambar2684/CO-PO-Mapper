import json
import os
import time
from google import genai
from google.genai import types
from pydantic import BaseModel
import streamlit as st

DEFAULT_MODEL = "gemini-3.5-flash-lite"


class COMappingPair(BaseModel):
    co_code: str
    mapped: str  # "Yes" or ""
    reason: str = ""  # Reason for why mapped is "Yes"; "" when unmapped


class PIMappingRow(BaseModel):
    pi_no: str
    mappings: list[COMappingPair]


class MappingResponse(BaseModel):
    results: list[PIMappingRow]


def get_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY", "")


def _build_po_prompt(
    course_code: str,
    course_name: str,
    po_id: str,
    cos: dict[str, str],
    po_pis: list[dict],
    co_codes: list[str],
) -> str:
    group_guidance = ""
    if po_id == "PO6":
        group_guidance = (
            "\nSpecial Guidance for PO6: Map 'Yes' whenever there is a genuine reason connecting the CO "
            "to real-world problem contexts, practical engineering applications, system reliability/safety, "
            "resource/efficiency/sustainability considerations, or societal impact."
        )
    elif po_id == "PO8":
        group_guidance = (
            "\nSpecial Guidance for PO8: Map 'Yes' whenever there is a genuine reason involving responsible "
            "engineering practice, correctness and integrity of work, ethical/professional judgment, or "
            "individual/team problem-solving and implementation."
        )

    return f"""
You are an expert NBA (National Board of Accreditation) Curriculum Auditor for Engineering.

Course Code: {course_code}
Course Name: {course_name}
Target Outcome Group: {po_id}

Course Outcomes (COs):
{json.dumps(cos, indent=2)}

Performance Indicators for {po_id}:
{json.dumps(po_pis, indent=2)}
{group_guidance}

Instructions:
1. Evaluate every Performance Indicator (pi_no) in {po_id} against every Course Outcome (co_code).
2. Give more "Yes" mappings that properly map according to the Course Outcome, with a clear, justifiable reason for why each is mapped as "Yes" (including direct alignment, technical concepts, methods, tools, analysis/design skills, and practical or supporting connections).
3. Keep blank ("") / no mappings as minimal as possible; only leave "" when there is no valid reason to map the Course Outcome to the Performance Indicator.
4. For every pair where mapped is "Yes", provide a concise, specific "reason" explaining why that CO maps to that PI. For every pair where mapped is "", set "reason" to "".
5. Include every pi_no from the list above and every co_code in {co_codes}.
"""


def _generate_with_retry(
    client: genai.Client,
    model_name: str,
    prompt: str,
    max_retries: int = 3,
) -> types.GenerateContentResponse:
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            return client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=MappingResponse,
                    temperature=0.2,
                ),
            )
        except Exception as exc:
            last_exc = exc
            err_msg = str(exc).upper()
            is_transient = "503" in err_msg or "UNAVAILABLE" in err_msg or "429" in err_msg
            if not is_transient or attempt == max_retries - 1:
                raise
            time.sleep(2 ** (attempt + 1))

    raise RuntimeError(f"Failed to generate content after {max_retries} attempts: {last_exc}")


def _group_pis_by_po(active_pis: list[dict]) -> tuple[list[str], dict[str, list[dict]]]:
    po_order: list[str] = []
    pis_by_po: dict[str, list[dict]] = {}
    for item in active_pis:
        po_id = item["po_id"]
        if po_id not in pis_by_po:
            po_order.append(po_id)
            pis_by_po[po_id] = []
        pis_by_po[po_id].append(item)
    return po_order, pis_by_po


def map_cos_with_reasons_via_api(
    course_code: str,
    course_name: str,
    cos: dict[str, str],
    active_pis: list[dict],
    model_name: str = DEFAULT_MODEL,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    api_key = get_api_key()
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is missing. Set it in .env locally or in Streamlit Cloud Secrets."
        )

    active_model = (model_name or DEFAULT_MODEL).strip()
    client = genai.Client(api_key=api_key)
    mapping_lookup: dict[str, dict[str, str]] = {}
    reason_lookup: dict[str, dict[str, str]] = {}

    po_order, pis_by_po = _group_pis_by_po(active_pis)
    co_codes = list(cos.keys())

    for po_id in po_order:
        prompt = _build_po_prompt(
            course_code=course_code,
            course_name=course_name,
            po_id=po_id,
            cos=cos,
            po_pis=pis_by_po[po_id],
            co_codes=co_codes,
        )

        response = _generate_with_retry(
            client=client,
            model_name=active_model,
            prompt=prompt,
        )

        parsed = MappingResponse.model_validate_json(response.text)
        for row in parsed.results:
            row_map: dict[str, str] = {}
            row_reasons: dict[str, str] = {}
            for pair in row.mappings:
                is_yes = str(pair.mapped).strip().lower() in {"yes", "y", "true", "1"}
                row_map[pair.co_code] = "Yes" if is_yes else ""
                row_reasons[pair.co_code] = (pair.reason or "").strip() if is_yes else ""
            for code in co_codes:
                row_map.setdefault(code, "")
                row_reasons.setdefault(code, "")
            mapping_lookup[row.pi_no] = row_map
            reason_lookup[row.pi_no] = row_reasons

    return mapping_lookup, reason_lookup


def map_cos_via_api(
    course_code: str,
    course_name: str,
    cos: dict[str, str],
    active_pis: list[dict],
    model_name: str = DEFAULT_MODEL,
) -> dict[str, dict[str, str]]:
    mapping_lookup, _ = map_cos_with_reasons_via_api(
        course_code=course_code,
        course_name=course_name,
        cos=cos,
        active_pis=active_pis,
        model_name=model_name,
    )
    return mapping_lookup