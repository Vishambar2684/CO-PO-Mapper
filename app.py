import json
from pathlib import Path

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

from utils.excel_export import generate_nba_excel
from utils.mapper_api import map_cos_with_reasons_via_api

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

PO_SET_FILES: dict[str, Path] = {
    "Second Year (PO1–PO11 + PSO1/PSO2)": BASE_DIR / "data" / "pi_po1_11.json",
    "Final Year (PO1–PO12 + PSO1/PSO2)": BASE_DIR / "data" / "pi_po1_12.json",
}

MODEL_OPTIONS: dict[str, str] = {
    "Gemini 3.5 Flash-Lite (Fast / Free Tier)": "gemini-3.5-flash-lite",
    "Gemini 3.8 Flash (Balanced)": "gemini-3.8-flash",
    "Gemini 4 Hydrogen (Flagship Efficiency)": "gemini-4-hydrogen",
}

st.set_page_config(
    page_title="NBA CO–PO & PSO Mapping System",
    page_icon="📊",
    layout="wide",
)


@st.cache_data
def load_master_pis(file_path_str: str) -> list[dict]:
    file_path = Path(file_path_str)
    if not file_path.exists():
        raise FileNotFoundError(f"Master PI file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as f:
        return json.load(f)


st.title("📊 NBA CO–PO & PSO Mapping Portal")
st.markdown(
    "Enter your Course Outcomes below and choose your **Curriculum / PO Set** and **Gemini Model**. "
    "The system maps COs against Program Outcomes, Performance Indicators, and PSOs via API."
)

with st.sidebar:
    st.header("1. Subject & Curriculum Set")
    selected_po_set = st.selectbox(
        "Curriculum / PO Set",
        options=list(PO_SET_FILES.keys()),
        index=0,
    )
    selected_model_label = st.selectbox(
        "Gemini Model",
        options=list(MODEL_OPTIONS.keys()),
        index=0,
    )
    selected_model = MODEL_OPTIONS[selected_model_label]

    course_code = st.text_input("Course Code", value="15211302")
    course_name = st.text_input("Course Short Name", value="ADSA")
    num_cos = st.number_input("Number of COs", min_value=3, max_value=8, value=6, step=1)

    st.divider()
    if st.button("Load Sample ADSA COs"):
        sample_cos = [
            "Analyze asymptotic complexity and solve recurrence relations for recursive algorithms.",
            "Apply greedy and divide-and-conquer strategies to solve optimization problems.",
            "Design dynamic programming algorithms for multi-stage decision problems.",
            "Explore and assess backtracking algorithms and solve maximum flow problems in networks.",
            "Apply branch-and-bound techniques and understand NP-completeness classifications.",
            "Choose and implement appropriate string and pattern matching algorithms based on problem context.",
        ]
        for idx, text in enumerate(sample_cos[: int(num_cos)], start=1):
            st.session_state[f"co_input_{idx}"] = text
        st.rerun()

# Clear stale generated results if the user switches curriculum sets or models
config_signature = f"{selected_po_set}|{selected_model}"
if st.session_state.get("last_config_signature") != config_signature:
    st.session_state["last_config_signature"] = config_signature
    st.session_state.pop("result_df", None)
    st.session_state.pop("reason_lookup", None)
    st.session_state.pop("active_course_code", None)
    st.session_state.pop("active_course_name", None)
    st.session_state.pop("active_po_set_label", None)
    st.session_state.pop("active_model_id", None)

try:
    active_pis = load_master_pis(str(PO_SET_FILES[selected_po_set]))
except Exception as e:
    st.error(f"Error loading PI master file: {e}")
    st.stop()

st.subheader("Step 1: Enter Course Outcomes (COs)")
cos_dict: dict[str, str] = {}
cols = st.columns(2)

for i in range(1, int(num_cos) + 1):
    co_label = f"{course_code.strip()}.{i}"
    with cols[(i - 1) % 2]:
        cos_dict[co_label] = st.text_area(
            label=f"CO{i} ({co_label})",
            placeholder="Enter Course Outcome statement...",
            height=85,
            key=f"co_input_{i}",
        )

available_groups = list(dict.fromkeys(row["po_id"] for row in active_pis))
st.caption(
    f"Active dataset: **{selected_po_set}** • Model: **`{selected_model}`** • "
    f"Included groups ({len(available_groups)}): `{', '.join(available_groups)}` ({len(active_pis)} PIs)"
)

st.subheader("Step 2: Generate Mapping")
if st.button("🚀 Generate CO–PO & PSO Mapping", type="primary"):
    if not course_code.strip():
        st.error("Please enter a Course Code first.")
    elif any(not val.strip() for val in cos_dict.values()):
        st.error("Please fill in all Course Outcome text boxes first.")
    elif not active_pis:
        st.error("No Performance Indicators found in the selected dataset.")
    else:
        try:
            with st.spinner(f"Mapping COs to PIs using `{selected_model}`..."):
                api_mapping, reason_lookup = map_cos_with_reasons_via_api(
                    course_code=course_code.strip(),
                    course_name=course_name.strip(),
                    cos=cos_dict,
                    active_pis=active_pis,
                    model_name=selected_model,
                )

            table_rows = []
            for item in active_pis:
                pi_no = item["pi_no"]
                row_data = {
                    "po_id": item["po_id"],
                    "po_statement": item["po_statement"],
                    "c_no": item["c_no"],
                    "competency": item["competency"],
                    "pi_no": pi_no,
                    "pi_statement": item["pi_statement"],
                }
                co_matches = api_mapping.get(pi_no, {})
                for co_key in cos_dict.keys():
                    val = co_matches.get(co_key, "")
                    row_data[co_key] = "Yes" if str(val).strip().lower() == "yes" else ""
                table_rows.append(row_data)

            st.session_state["result_df"] = pd.DataFrame(table_rows)
            st.session_state["reason_lookup"] = reason_lookup
            st.session_state["active_course_code"] = course_code.strip()
            st.session_state["active_course_name"] = course_name.strip()
            st.session_state["active_po_set_label"] = selected_po_set
            st.session_state["active_model_id"] = selected_model
            st.success(f"Mapping generated using `{selected_model}` for {selected_po_set}!")

        except Exception as e:
            st.error(f"API Error: {e}")

if "result_df" in st.session_state:
    st.divider()
    st.subheader("Step 3: Review & Edit PI Mapping Table")
    st.caption(
        f"Dataset: **{st.session_state.get('active_po_set_label', selected_po_set)}** | "
        f"Model: **`{st.session_state.get('active_model_id', selected_model)}`**"
    )
    edited_df = st.data_editor(
        st.session_state["result_df"],
        use_container_width=True,
        hide_index=True,
        column_config={
            "po_id": None,
            "po_statement": st.column_config.TextColumn("Program Outcomes", width="medium", disabled=True),
            "c_no": st.column_config.TextColumn("C.No", width="small", disabled=True),
            "competency": st.column_config.TextColumn("Competencies", width="medium", disabled=True),
            "pi_no": st.column_config.TextColumn("PI No.", width="small", disabled=True),
            "pi_statement": st.column_config.TextColumn("Performance Indicators", width="large", disabled=True),
        },
    )

    st.subheader("Step 4: Computed CO–PO & PSO Articulation Matrix (Levels 1–3)")
    active_code = st.session_state["active_course_code"]
    active_name = st.session_state["active_course_name"]
    co_columns = [c for c in edited_df.columns if c.startswith(f"{active_code}.")]

    summary_data = []
    for po_id, grp in edited_df.groupby("po_id", sort=False):
        total_pi_count = len(grp)
        s_row = {"PO / PSO": po_id}
        for co_col in co_columns:
            yes_cnt = (grp[co_col].astype(str).str.strip().str.lower() == "yes").sum()
            pct = (yes_cnt / total_pi_count) * 100 if total_pi_count > 0 else 0
            if pct >= 60:
                s_row[co_col] = 3
            elif pct >= 40:
                s_row[co_col] = 2
            elif pct > 0:
                s_row[co_col] = 1
            else:
                s_row[co_col] = "-"
        summary_data.append(s_row)

    summary_df = pd.DataFrame(summary_data)
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    excel_file_bytes = generate_nba_excel(
        pi_df=edited_df,
        summary_df=summary_df,
        course_code=active_code,
        course_name=active_name,
        cos_dict=cos_dict,
        reason_lookup=st.session_state.get("reason_lookup", {}),
    )

    st.download_button(
        label="📥 Download Complete NBA Excel Sheet (.xlsx)",
        data=excel_file_bytes,
        file_name=f"{active_code}_{active_name}_CO_PO_Mapping.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )