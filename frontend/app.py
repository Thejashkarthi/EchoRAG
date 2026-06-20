"""
app.py — Streamlit Chatbot Frontend
Features: F03 F07 F11 F12
Run: streamlit run frontend/app.py
"""

import streamlit as st
import requests
import uuid
import json
import os
from datetime import datetime

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="PlacementPulse — Placement Drive Chatbot",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── CSS — Full dark mode, no white gaps, all text white ───────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

/* ═══ KILL THE WHITE TOP & BOTTOM BARS ═══ */
header[data-testid="stHeader"]          { background: #0a0a16 !important; border-bottom: none !important; }
[data-testid="stToolbar"]               { display: none !important; }
[data-testid="stDecoration"]            { display: none !important; }
[data-testid="stStatusWidget"]          { display: none !important; }
#MainMenu                               { visibility: hidden !important; }
footer                                  { visibility: hidden !important; height: 0 !important; }

/* ═══ FULL-PAGE DARK CANVAS ═══ */
html, body {
    background: #0a0a16 !important;
    color: #ffffff !important;
    font-family: 'Inter', sans-serif !important;
    margin: 0 !important; padding: 0 !important;
}
[data-testid="stAppViewContainer"]      { background: #0a0a16 !important; }
[data-testid="stMain"]                  { background: #0a0a16 !important; }
.main .block-container {
    background: #0a0a16 !important;
    padding-top: 0.8rem !important;
    padding-bottom: 0rem !important;
    max-width: 100% !important;
}

/* ═══ FORCE ALL TEXT WHITE ═══ */
p, span, div, label, li, td, th,
h1, h2, h3, h4, h5, h6,
[data-testid="stMarkdownContainer"] *,
[data-testid="stText"],
[data-testid="stChatMessageContent"] *  { color: #ffffff !important; }

/* Transparent internal containers */
[data-testid="stVerticalBlock"],
[data-testid="stHorizontalBlock"],
[data-testid="stMarkdownContainer"],
[data-testid="stChatMessageContent"]    { background: transparent !important; }

/* ═══ SIDEBAR ═══ */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0e0e28 0%, #13132b 100%) !important;
    border-right: 1px solid rgba(99,102,241,0.2) !important;
}
[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
[data-testid="stSidebarContent"] { background: transparent !important; }

/* ═══ CHAT MESSAGES ═══ */
[data-testid="stChatMessage"] {
    background: rgba(16, 16, 40, 0.9) !important;
    border: 1px solid rgba(99,102,241,0.18) !important;
    border-radius: 16px !important;
    margin-bottom: 0.6rem !important;
    backdrop-filter: blur(10px) !important;
}
[data-testid="stChatMessage"] p  { color: #f1f5f9 !important; }
[data-testid="stChatMessage"] li { color: #f1f5f9 !important; }
[data-testid="stChatMessage"] strong { color: #a5b4fc !important; }
[data-testid="stChatMessage"] em { color: #c7d2fe !important; }

/* ═══ CHAT INPUT — KILL WHITE BAR AT BOTTOM ═══ */
[data-testid="stChatInputContainer"] {
    background: #0a0a16 !important;
    border-top: 1px solid rgba(99,102,241,0.2) !important;
    padding: 0.6rem 1rem 0.8rem !important;
}
[data-testid="stChatInputContainer"] > div {
    background: rgba(16, 16, 40, 0.95) !important;
    border: 1px solid rgba(99,102,241,0.4) !important;
    border-radius: 14px !important;
}
[data-testid="stChatInputContainer"] textarea {
    background: transparent !important;
    color: #ffffff !important;
    caret-color: #a5b4fc !important;
    font-family: 'Inter', sans-serif !important;
}
[data-testid="stChatInputContainer"] textarea::placeholder { color: #4a5568 !important; }
[data-testid="stChatInputContainer"] button {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    border: none !important;
    border-radius: 10px !important;
}
[data-testid="stChatInputContainer"] button svg { fill: white !important; }

/* ═══ SELECTBOXES ═══ */
[data-testid="stSelectbox"] label         { color: #a5b4fc !important; font-size: 0.72rem !important; font-weight: 700 !important; text-transform: uppercase !important; letter-spacing: 1.5px !important; }
[data-testid="stSelectbox"] > div > div   { background: rgba(16,16,40,0.9) !important; border: 1px solid rgba(99,102,241,0.3) !important; border-radius: 10px !important; color: #ffffff !important; }
[data-testid="stSelectbox"] span          { color: #ffffff !important; }
[data-baseweb="select"] *                 { background: #13132b !important; color: #ffffff !important; }
[data-baseweb="popover"] ul              { background: #13132b !important; border: 1px solid rgba(99,102,241,0.3) !important; }
[data-baseweb="popover"] li:hover        { background: rgba(99,102,241,0.2) !important; }
[data-baseweb="option"]                  { color: #ffffff !important; }

/* ═══ BUTTONS ═══ */
.stButton > button {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    font-size: 0.8rem !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 8px 24px rgba(99,102,241,0.45) !important;
}
.stButton > button p, .stButton > button span { color: #ffffff !important; }

/* ═══ METRIC ═══ */
[data-testid="stMetric"]                         { background: rgba(16,16,40,0.6) !important; border: 1px solid rgba(99,102,241,0.15) !important; border-radius: 10px !important; padding: 0.4rem !important; }
[data-testid="stMetric"] label                   { color: #94a3b8 !important; font-size: 0.7rem !important; }
[data-testid="stMetricValue"]                    { color: #ffffff !important; font-weight: 700 !important; }
[data-testid="stMetricDeltaIcon-None"]           { display: none !important; }

/* ═══ DIVIDER ═══ */
hr { border-color: rgba(99,102,241,0.15) !important; margin: 0.7rem 0 !important; }

/* ═══ ALERTS ═══ */
[data-testid="stAlertContainer"]        { border-radius: 12px !important; }
[data-testid="stAlertContainer"] p      { color: #ffffff !important; }
[data-testid="stAlertContainer"] *      { color: #ffffff !important; }

/* ═══ EXPANDER ═══ */
[data-testid="stExpander"] {
    background: rgba(16,16,40,0.7) !important;
    border: 1px solid rgba(99,102,241,0.2) !important;
    border-radius: 14px !important;
}
[data-testid="stExpander"] summary      { background: rgba(16,16,40,0.7) !important; border-radius: 14px !important; }
[data-testid="stExpander"] summary span { color: #e2e8f0 !important; }
[data-testid="stExpander"] svg          { fill: #a5b4fc !important; }

/* ═══ FILE UPLOADER ═══ */
[data-testid="stFileUploader"] {
    background: transparent !important;
}
[data-testid="stFileUploader"] label { color: #c4c9d4 !important; }
[data-testid="stFileUploader"] section {
    background: rgba(16,16,40,0.9) !important;
    border: 2px dashed rgba(99,102,241,0.4) !important;
    border-radius: 14px !important;
    padding: 1rem !important;
}
[data-testid="stFileUploader"] section > div { color: #94a3b8 !important; }
[data-testid="stFileUploader"] section small { color: #64748b !important; }
[data-testid="stFileUploader"] section button {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}
[data-testid="stFileUploader"] section span,
[data-testid="stFileUploader"] section p { color: #e2e8f0 !important; }
[data-testid="stFileUploaderDropzone"] { background: rgba(16,16,40,0.9) !important; border: none !important; }
[data-testid="stFileUploaderDropzone"] * { color: #e2e8f0 !important; }
[data-testid="stFileUploaderDropzone"] small { color: #64748b !important; }
[data-testid="stFileUploaderDropzone"] button {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    color: #ffffff !important; border: none !important;
}
/* Uploaded file name tag */
[data-testid="stFileUploaderFile"] { background: rgba(99,102,241,0.15) !important; border-radius: 8px !important; }
[data-testid="stFileUploaderFile"] * { color: #e2e8f0 !important; }
[data-testid="stFileUploaderDeleteBtn"] { color: #ef4444 !important; }

/* Inline code in markdown (format badges) */
[data-testid="stExpander"] code {
    background: rgba(99,102,241,0.2) !important;
    color: #c7d2fe !important;
    padding: 2px 6px !important;
    border-radius: 4px !important;
    font-size: 0.8rem !important;
}

/* ═══ FORM INPUTS ═══ */
[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stTextArea"] textarea {
    background: rgba(16,16,40,0.9) !important;
    color: #ffffff !important;
    border: 1px solid rgba(99,102,241,0.3) !important;
    border-radius: 8px !important;
    font-family: 'Inter', sans-serif !important;
}
[data-testid="stTextInput"] input::placeholder,
[data-testid="stTextArea"] textarea::placeholder { color: #4a5568 !important; }
[data-testid="stTextInput"] label,
[data-testid="stTextArea"] label,
[data-testid="stNumberInput"] label { color: #c4c9d4 !important; font-size: 0.85rem !important; }

/* ═══ FORM SUBMIT BUTTON ═══ */
[data-testid="stFormSubmitButton"] > button {
    background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
    color: white !important; border: none !important; border-radius: 10px !important; font-weight: 600 !important;
}

/* ═══ INFO BOXES ═══ */
.stInfo, [data-testid="stInfo"] { background: rgba(56,189,248,0.08) !important; border-left: 4px solid #38bdf8 !important; }

/* ═══ CUSTOM COMPONENTS ═══ */
.main-header {
    text-align: center;
    padding: 0.3rem 0 0.1rem;
    background: linear-gradient(135deg, #818cf8 0%, #a78bfa 50%, #38bdf8 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    font-size: 2.5rem;
    font-weight: 800;
    letter-spacing: -1px;
}
.sub-header {
    text-align: center;
    color: #64748b !important;
    font-size: 0.9rem;
    margin-bottom: 0.8rem;
}
.source-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(99,102,241,0.15);
    border: 1px solid rgba(99,102,241,0.35);
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 0.74rem;
    color: #c7d2fe !important;
    margin-top: 6px;
    font-family: 'JetBrains Mono', monospace;
}
.filter-header {
    color: #818cf8 !important;
    font-size: 0.68rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 2px !important;
    margin-bottom: 0.25rem !important;
}

/* ═══ SCROLLBAR ═══ */
::-webkit-scrollbar       { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: #0a0a16; }
::-webkit-scrollbar-thumb { background: rgba(99,102,241,0.35); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: rgba(99,102,241,0.65); }

</style>
""", unsafe_allow_html=True)

# ── Config ────────────────────────────────────────────────────────────────────
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "experiences.json")

# ── Session State Init ────────────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())


# ── Load companies/roles ──────────────────────────────────────────────────────
@st.cache_data(ttl=60)
def load_companies_roles():
    """Load companies and roles from backend API or local JSON fallback."""
    try:
        resp = requests.get(f"{API_BASE_URL}/companies", timeout=3)
        if resp.status_code == 200:
            data = resp.json()
            return ["All"] + data.get("companies", []), ["All"] + data.get("roles", [])
    except Exception:
        pass
    try:
        with open(DATA_PATH, "r") as f:
            data = json.load(f)
        return ["All"] + sorted(set(e["company"] for e in data)), \
               ["All"] + sorted(set(e["role"] for e in data))
    except Exception:
        return ["All"], ["All"]


companies, roles = load_companies_roles()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
    <div style='text-align:center; padding: 0.5rem 0 0.3rem;'>
        <span style='font-size:2rem;'>🎯</span>
        <div style='font-size:1.2rem; font-weight:800; background: linear-gradient(135deg,#818cf8,#a78bfa); -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;'>PlacementPulse</div>
        <div style='font-size:0.75rem; color:#64748b; margin-top:2px;'>AI Placement Advisor</div>
    </div>
    """, unsafe_allow_html=True)
    st.divider()

    # F03: Company filter
    st.markdown('<p class="filter-header">🏢 Company</p>', unsafe_allow_html=True)
    selected_company = st.selectbox("Company", options=companies, key="company_filter", label_visibility="collapsed")

    st.markdown("<div style='height:0.4rem'></div>", unsafe_allow_html=True)

    # F03: Role filter
    st.markdown('<p class="filter-header">💼 Role</p>', unsafe_allow_html=True)
    selected_role = st.selectbox("Role", options=roles, key="role_filter", label_visibility="collapsed")

    st.divider()

    st.markdown('<p class="filter-header">⚡ Session</p>', unsafe_allow_html=True)
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🗑️ Clear", use_container_width=True):
            st.session_state.messages = []
            try:
                requests.delete(f"{API_BASE_URL}/memory/{st.session_state.session_id}", timeout=2)
            except Exception:
                pass
            st.session_state.session_id = str(uuid.uuid4())
            st.rerun()
    with col2:
        if st.button("🔀 New", use_container_width=True):
            st.session_state.messages = []
            st.session_state.session_id = str(uuid.uuid4())
            st.rerun()

    st.divider()

    st.markdown('<p class="filter-header">📊 Database</p>', unsafe_allow_html=True)
    try:
        resp = requests.get(f"{API_BASE_URL}/companies", timeout=2)
        if resp.status_code == 200:
            data = resp.json()
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Companies", len(data.get("companies", [])))
            with col2:
                st.metric("Roles", len(data.get("roles", [])))
    except Exception:
        st.markdown("<div style='color:#ef4444; font-size:0.75rem;'>⚠️ Backend offline</div>", unsafe_allow_html=True)



# ── Main Area ─────────────────────────────────────────────────────────────────
st.markdown('<h1 class="main-header">🎯 PlacementPulse</h1>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">Ask anything about placement drives — powered by real interview experiences</p>', unsafe_allow_html=True)

# Active filter pill
if selected_company != "All" or selected_role != "All":
    parts = []
    if selected_company != "All":
        parts.append(f"🏢 {selected_company}")
    if selected_role != "All":
        parts.append(f"💼 {selected_role}")
    st.info(f"🔍 Filtering by: **{'  ·  '.join(parts)}**")

# ── Welcome message ───────────────────────────────────────────────────────────
if not st.session_state.messages:
    with st.chat_message("assistant"):
        st.markdown("""
👋 **Hello! I'm your PlacementPulse advisor.**

I have real interview experiences from **TCS, Infosys, Amazon, Google, Flipkart, Zoho** and 20+ more companies.

Try asking:
- *"What was the TCS interview process?"*
- *"What coding questions does Amazon ask?"*
- *"Any tips for cracking Zoho interviews?"*
- *"How many rounds does Infosys have?"*

Use the **sidebar** to filter by company or role 🚀
        """)

# ── Render chat history ───────────────────────────────────────────────────────
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("source"):
            src_list = msg["source"]
            # source is a list of dicts [{company, role, year}, ...]
            if isinstance(src_list, dict):       # backwards-compat for old sessions
                src_list = [src_list]
            badges = "&nbsp;&nbsp;|&nbsp;&nbsp;".join(
                f'📎 {s["company"]} &nbsp;·&nbsp; {s["role"]} &nbsp;·&nbsp; {s["year"]}'
                for s in src_list
            )
            st.markdown(
                f'<div class="source-badge">{badges}</div>',
                unsafe_allow_html=True
            )
        if msg.get("is_fallback"):
            st.warning("No experiences found for this query. Submit yours below!", icon="⚠️")

# ── Chat input ────────────────────────────────────────────────────────────────
if prompt := st.chat_input("Ask about a company, role, or interview process..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Searching interview experiences..."):
            try:
                payload = {
                    "query": prompt,
                    "session_id": st.session_state.session_id,
                    "company": selected_company if selected_company != "All" else None,
                    "role": selected_role if selected_role != "All" else None,
                }
                response = requests.post(f"{API_BASE_URL}/chat", json=payload, timeout=30)
                response.raise_for_status()
                data = response.json()

                answer      = data["answer"]
                source      = data.get("source")
                is_fallback = data.get("is_fallback", False)

                st.markdown(answer)

                if source and not is_fallback:
                    # source is a list of dicts [{company, role, year}, ...]
                    if isinstance(source, dict):   # backwards-compat
                        source = [source]
                    badges = "&nbsp;&nbsp;|&nbsp;&nbsp;".join(
                        f'📎 {s["company"]} &nbsp;·&nbsp; {s["role"]} &nbsp;·&nbsp; {s["year"]}'
                        for s in source
                    )
                    st.markdown(
                        f'<div class="source-badge">{badges}</div>',
                        unsafe_allow_html=True
                    )
                if is_fallback:
                    st.warning("No experiences found for this query. Submit yours below!", icon="⚠️")

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "source": source,
                    "is_fallback": is_fallback
                })

            except requests.exceptions.ConnectionError:
                err = "⚠️ Cannot connect to backend. Make sure FastAPI is running (`run.bat`)."
                st.error(err)
                st.session_state.messages.append({"role": "assistant", "content": err})
            except Exception as e:
                err = f"⚠️ Error: {str(e)}"
                st.error(err)
                st.session_state.messages.append({"role": "assistant", "content": err})

# ── Submit experience ─────────────────────────────────────────────────────────
st.divider()
with st.expander("📝 Submit Your Interview Experience", expanded=False):
    st.markdown("**Help future students** by sharing your placement experience!")

    with st.form("submit_form", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            sub_company = st.text_input("Company *", placeholder="e.g., TCS")
        with col2:
            sub_role    = st.text_input("Role *", placeholder="e.g., Software Engineer")
        with col3:
            sub_year    = st.number_input("Year *", min_value=2015, max_value=2030, value=datetime.now().year)

        sub_rounds    = st.text_input("Interview Rounds", placeholder="Online Test, Technical Round, HR (comma-separated)")
        sub_questions = st.text_area("Questions Asked", placeholder="One question per line", height=90)
        sub_experience = st.text_area("Your Experience *",
            placeholder="Describe the interview process, difficulty, tips, package...", height=180)

        if st.form_submit_button("🚀 Submit Experience", use_container_width=True):
            if not sub_company or not sub_role or not sub_experience:
                st.error("Please fill in Company, Role, and Experience.")
            elif len(sub_experience) < 50:
                st.error("Experience should be at least 50 characters.")
            else:
                payload = {
                    "company": sub_company, "role": sub_role, "year": int(sub_year),
                    "rounds": [r.strip() for r in sub_rounds.split(",") if r.strip()],
                    "questions_asked": [q.strip() for q in sub_questions.split("\n") if q.strip()],
                    "experience": sub_experience
                }
                try:
                    resp = requests.post(f"{API_BASE_URL}/submit", json=payload, timeout=15)
                    resp.raise_for_status()
                    st.success(resp.json()["message"])
                    load_companies_roles.clear()
                    st.rerun()
                except requests.exceptions.ConnectionError:
                    st.error("Cannot connect to backend. Start FastAPI first.")
                except Exception as e:
                    st.error(f"Submission failed: {str(e)}")
# ── Upload experience file ────────────────────────────────────────────────────
with st.expander("📄 Upload Interview Experience File", expanded=False):
    st.markdown("""
**Upload a document** containing an interview experience in **any format**.
The AI will automatically extract the company, role, rounds, questions, and experience details!

Supported formats: `.txt`, `.md`, `.pdf`, `.docx`
    """)

    uploaded_file = st.file_uploader(
        "Choose a file",
        type=["txt", "md", "pdf", "docx", "doc"],
        key="experience_upload",
        label_visibility="collapsed"
    )

    if uploaded_file is not None:
        st.info(f"📎 **{uploaded_file.name}** ({uploaded_file.size:,} bytes)")

        if st.button("🤖 Parse & Ingest with AI", use_container_width=True, key="upload_btn"):
            with st.spinner("Parsing document with Gemini AI..."):
                try:
                    files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type or "application/octet-stream")}
                    resp = requests.post(f"{API_BASE_URL}/upload", files=files, timeout=120)
                    resp.raise_for_status()
                    result = resp.json()

                    st.success(result["message"])

                    parsed = result.get("parsed", {})
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Company", parsed.get("company", "?"))
                    with col2:
                        st.metric("Role", parsed.get("role", "?"))
                    with col3:
                        st.metric("Year", parsed.get("year", "?"))

                    col4, col5 = st.columns(2)
                    with col4:
                        st.metric("Rounds", len(parsed.get("rounds", [])))
                    with col5:
                        st.metric("Questions", parsed.get("questions_count", 0))

                    if parsed.get("rounds"):
                        st.markdown("**Rounds:** " + " → ".join(parsed["rounds"]))

                    load_companies_roles.clear()

                except requests.exceptions.ConnectionError:
                    st.error("Cannot connect to backend. Start FastAPI first.")
                except requests.exceptions.HTTPError as e:
                    try:
                        detail = e.response.json().get("detail", str(e))
                    except Exception:
                        detail = str(e)
                    st.error(f"Upload failed: {detail}")
                except Exception as e:
                    st.error(f"Upload failed: {str(e)}")


