import os
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

CONFIDENCE_BADGES = {
    "high": "🟢 high",
    "medium": "🟡 medium",
    "low": "🔴 low",
}
FLAG_LABELS = {
    "unreadable_text": "Unreadable text",
    "uncertain_arrow": "Uncertain arrows",
    "missing_connection": "Missing connections",
    "potentially_incorrect": "Potentially incorrect interpretations",
}
VERIFICATION_LABELS = {
    "pending": "Pending human review",
    "verified": "Verified by human",
    "needs_correction": "Needs correction",
}


def _extract_error(response: requests.Response) -> str:
    try:
        detail = response.json().get("detail")
        if detail:
            return str(detail)
    except ValueError:
        pass
    return f"{response.status_code} {response.reason}"


def _format_component_rows(components: list[dict], flags: list[dict]) -> list[dict]:
    flags_by_target: dict[str, list[str]] = {}
    for flag in flags:
        target = flag.get("target_id")
        if target:
            flags_by_target.setdefault(target, []).append(
                FLAG_LABELS.get(flag.get("category", ""), flag.get("category", ""))
            )
    rows = []
    for comp in components:
        conf = comp.get("confidence", "medium")
        rows.append({
            "ID": comp.get("id", ""),
            "Label": comp.get("label", ""),
            "Type": comp.get("type", ""),
            "Confidence": CONFIDENCE_BADGES.get(conf, conf),
            "Flags": ", ".join(dict.fromkeys(flags_by_target.get(comp.get("id", ""), []))) or "—",
            "Description": comp.get("description") or "",
        })
    return rows


def _format_relationship_rows(relationships: list[dict], flags: list[dict]) -> list[dict]:
    flags_by_target: dict[str, list[str]] = {}
    for flag in flags:
        target = flag.get("target_id")
        if target:
            flags_by_target.setdefault(target, []).append(
                FLAG_LABELS.get(flag.get("category", ""), flag.get("category", ""))
            )
    rows = []
    for rel in relationships:
        rel_key = f"{rel.get('source', '')} -> {rel.get('target', '')}"
        conf = rel.get("confidence", "medium")
        rows.append({
            "Source": rel.get("source", ""),
            "Target": rel.get("target", ""),
            "Type": rel.get("type", ""),
            "Label": rel.get("label") or "",
            "Confidence": CONFIDENCE_BADGES.get(conf, conf),
            "Flags": ", ".join(dict.fromkeys(flags_by_target.get(rel_key, []))) or "—",
        })
    return rows


st.set_page_config(page_title="VisioAI", page_icon="🔎", layout="wide")
st.title("VisioAI")
st.caption("AI-powered visual interpretation for diagrams, flowcharts, screenshots and educational images.")

with st.sidebar:
    st.header("Analysis settings")
    prompt_type = st.selectbox(
        "Interpretation mode",
        ["complete", "identification", "relationships"],
        format_func=lambda x: {
            "complete": "Complete interpretation",
            "identification": "Visual identification",
            "relationships": "Relationship extraction",
        }[x],
    )
    st.caption("Complete mode is recommended for most images.")
    st.divider()
    st.subheader("API status")
    try:
        status = requests.get(f"{API_BASE}/", timeout=3)
        st.success("Backend connected" if status.ok else "Backend unavailable")
    except requests.RequestException:
        st.error("Backend unavailable. Start FastAPI first.")

uploaded = st.file_uploader("Upload a diagram, flowchart or screenshot", type=["png", "jpg", "jpeg"])
if uploaded:
    left, right = st.columns([1, 1])
    with left:
        st.image(uploaded, caption=uploaded.name, use_container_width=True)
    with right:
        st.subheader("Analyze image")
        if st.button("Interpret image", type="primary", use_container_width=True):
            with st.spinner("Sending image to Gemini for analysis..."):
                try:
                    uploaded.seek(0)
                    response = requests.post(
                        f"{API_BASE}/analyze",
                        files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                        data={"prompt_type": prompt_type},
                        timeout=180,
                    )
                    if not response.ok:
                        st.error(f"Analysis failed: {_extract_error(response)}")
                    else:
                        st.session_state["last_result"] = response.json()
                        st.success("Interpretation complete. Review results and confidence flags below.")
                except requests.RequestException as exc:
                    st.error(f"Request failed: {exc}")

payload = st.session_state.get("last_result")
if payload:
    result = payload["analysis"]
    verification = payload.get("verification") or {"status": "pending", "notes": "", "checked_flags": []}
    components = result.get("components", [])
    relationships = result.get("relationships", [])
    flags = result.get("flags", [])

    st.divider()
    st.header("Interpretation")
    st.subheader("Overview")
    st.write(result.get("description", ""))
    ver_status = verification.get("status", "pending")
    st.caption(
        f"Image type: {result.get('image_type', 'Unknown')} · "
        f"Analysis ID: {payload.get('analysis_id')} · "
        f"Verification: {VERIFICATION_LABELS.get(ver_status, ver_status)}"
    )

    st.subheader("Confidence and error detection")
    st.warning(
        result.get(
            "confidence_disclaimer",
            "Model-reported confidence is a heuristic self-assessment, not a calibrated probability. Confirm flagged items with human verification.",
        )
    )

    comp_low = sum(1 for c in components if c.get("confidence") == "low")
    comp_med = sum(1 for c in components if c.get("confidence") == "medium")
    rel_low = sum(1 for r in relationships if r.get("confidence") == "low")
    rel_med = sum(1 for r in relationships if r.get("confidence") == "medium")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Components", len(components), f"{comp_low} low · {comp_med} med conf", delta_color="off")
    m2.metric("Relationships", len(relationships), f"{rel_low} low · {rel_med} med conf", delta_color="off")
    m3.metric("Detected flags", len(flags))
    m4.metric("Human verification", VERIFICATION_LABELS.get(ver_status, ver_status))

    c1, c2, c3, c4 = st.columns(4)
    counts = {key: sum(1 for f in flags if f.get("category") == key) for key in FLAG_LABELS}
    c1.metric("Unreadable text", counts["unreadable_text"])
    c2.metric("Uncertain arrows", counts["uncertain_arrow"])
    c3.metric("Missing connections", counts["missing_connection"])
    c4.metric("Potentially incorrect", counts["potentially_incorrect"])

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        f"Flags ({len(flags)})",
        "Components",
        "Relationships",
        "Steps",
        "Uncertainty",
        "Human verification",
    ])

    with tab1:
        if not flags:
            st.success("No unreadable text, uncertain arrows, missing connections, or potential errors flagged.")
        else:
            flag_rows = [
                {
                    "Category": FLAG_LABELS.get(f.get("category", ""), f.get("category", "")),
                    "Severity": f.get("severity", "medium"),
                    "Source": f.get("source", "model"),
                    "Target": f.get("target_id") or "—",
                    "Details": f.get("message", ""),
                }
                for f in flags
            ]
            st.dataframe(flag_rows, use_container_width=True)

    with tab2:
        st.dataframe(_format_component_rows(components, flags), use_container_width=True)

    with tab3:
        st.dataframe(_format_relationship_rows(relationships, flags), use_container_width=True)

    with tab4:
        for i, step in enumerate(result.get("steps", []), 1):
            st.write(f"{i}. {step}")

    with tab5:
        st.write("**Uncertainties**")
        st.write(result.get("uncertainties", []) or ["None reported"])
        st.write("**Limitations**")
        st.write(result.get("limitations", []) or ["None reported"])

    with tab6:
        st.caption(
            "Do not treat model confidence as calibrated probability. "
            "Review flagged elements against the source image and record your verification."
        )
        analysis_id = payload["analysis_id"]
        checked_existing = set(verification.get("checked_flags", []))
        checked_now: list[str] = []
        if flags:
            st.write("**Confirm reviewed flags:**")
            for idx, flag in enumerate(flags):
                cat_label = FLAG_LABELS.get(flag.get("category", ""), flag.get("category", ""))
                target = f" ({flag['target_id']})" if flag.get("target_id") else ""
                flag_label = f"[{flag.get('source', 'model')} | {cat_label}{target}] {flag.get('message', '')}"
                if st.checkbox(
                    flag_label,
                    value=flag_label in checked_existing,
                    key=f"verify_flag_{analysis_id}_{idx}",
                ):
                    checked_now.append(flag_label)

        status_options = ["pending", "verified", "needs_correction"]
        current_idx = status_options.index(ver_status) if ver_status in status_options else 0
        chosen_status = st.selectbox(
            "Verification status",
            status_options,
            index=current_idx,
            format_func=lambda s: VERIFICATION_LABELS[s],
            key=f"verify_status_{analysis_id}",
        )
        notes_input = st.text_area(
            "Human verification notes (e.g. unreadable text transcription or corrected connections)",
            value=verification.get("notes", ""),
            key=f"verify_notes_{analysis_id}",
        )
        if st.button("Save human verification", type="primary", key=f"save_verify_{analysis_id}"):
            try:
                ver_resp = requests.post(
                    f"{API_BASE}/analyses/{analysis_id}/verify",
                    json={
                        "status": chosen_status,
                        "notes": notes_input,
                        "checked_flags": checked_now,
                    },
                    timeout=15,
                )
                if not ver_resp.ok:
                    st.error(f"Could not save verification: {_extract_error(ver_resp)}")
                else:
                    st.session_state["last_result"]["verification"] = ver_resp.json()["verification"]
                    st.success("Human verification saved and reports updated.")
                    st.rerun()
            except requests.RequestException as exc:
                st.error(f"Verification request failed: {exc}")

    col1, col2 = st.columns(2)
    with col1:
        st.link_button("Download PDF report", f"{API_BASE}/reports/{payload['analysis_id']}/pdf")
    with col2:
        st.link_button("Download Markdown report", f"{API_BASE}/reports/{payload['analysis_id']}/md")

st.divider()
st.subheader("Recent analysis history")
try:
    items = requests.get(f"{API_BASE}/history", timeout=5).json().get("items", [])
    if items:
        st.dataframe(items, use_container_width=True)
    else:
        st.info("No analyses saved yet.")
except requests.RequestException:
    st.info("History appears when the backend is running.")
