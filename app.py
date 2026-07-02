"""
Autonomous Research Agent — Streamlit edition
=============================================
Web UI for the Sarvam-105B research agent. The agent loop is identical to the
CLI version; only the input/output layer changes:
  - write_file  ->  save_report (report is offered as a browser download,
                    since a cloud server has no user Desktop)
  - console log ->  live terminal-style action feed in the page

Local run:
  pip install -r requirements.txt
  $env:SARVAM_API_KEY = "your_key"
  streamlit run app.py

Deployed:  key goes in Streamlit Cloud -> App settings -> Secrets:
  SARVAM_API_KEY = "your_key"
"""

import os
import json
from datetime import datetime

import streamlit as st
from openai import OpenAI
from ddgs import DDGS

# ---------------------------------------------------------------------------
# Page setup + styling
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Autonomous Research Agent", page_icon="",
                   layout="centered")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Special+Elite&display=swap');

.agent-log {
    background: #F8F9FA;
    color: #202124;
    font-family: 'Special Elite', 'Courier New', monospace;
    font-size: 0.85rem;
    padding: 16px 18px;
    border-radius: 8px;
    border: 1px solid #DADCE0;
    border-top: 4px solid transparent;
    border-image: linear-gradient(to right,
        #4285F4 0 25%, #EA4335 25% 50%,
        #FBBC05 50% 75%, #34A853 75% 100%) 1;
    line-height: 1.9;
    white-space: pre-wrap;
}
.agent-log .tool { color: #4285F4; font-weight: 700; }
</style>
""", unsafe_allow_html=True)

st.title("Autonomous Research Agent")
st.caption("Give it a topic. It searches the live web, synthesizes findings "
           "with citations, and hands you a formatted report — on its own. "
           "Powered by Sarvam AI.")

# ---------------------------------------------------------------------------
# API key: Streamlit secrets first, then environment variable
# ---------------------------------------------------------------------------
try:
    API_KEY = st.secrets["SARVAM_API_KEY"]
except Exception:
    API_KEY = os.environ.get("SARVAM_API_KEY", "")

if not API_KEY:
    st.error("No SARVAM_API_KEY found. Add it in App settings → Secrets "
             "(deployed) or set the environment variable (local).")
    st.stop()

client = OpenAI(base_url="https://api.sarvam.ai/v1", api_key=API_KEY,
                timeout=60.0)

# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    MODEL = st.selectbox("Model", ["sarvam-105b", "sarvam-30b"],
                         help="105B: flagship quality. 30B: faster, cheaper.")
    MAX_STEPS = st.slider("Max agent steps", 6, 16, 12,
                          help="Hard cap on the think→act loop.")
    st.divider()
    st.markdown("**How it works**\n\n"
                "1. The model requests a tool\n"
                "2. Python executes it here\n"
                "3. The result is fed back\n"
                "4. Repeat until the report is saved\n\n"
                "Tools: `web_search` · `save_report` · `get_current_time`")

MAX_TOKENS = 4096

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
def web_search(query: str) -> str:
    try:
        results = list(DDGS().text(query, max_results=6))
    except Exception as e:
        return f"Search failed: {e}"
    if not results:
        return "No results found."
    return "\n\n".join(
        f"[{i}] {r.get('title', '')}\n    URL: {r.get('href', '')}\n"
        f"    {r.get('body', '')}"
        for i, r in enumerate(results, 1)
    )


def save_report(filename: str, content: str) -> str:
    """Cloud version of write_file: stash the report for browser download."""
    if not filename.lower().endswith(".txt"):
        filename += ".txt"
    st.session_state["report_name"] = filename
    st.session_state["report_content"] = content
    return f"Report saved as {filename} ({len(content):,} characters). Done."


def get_current_time() -> str:
    return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


TOOLS = [
    {"type": "function", "function": {
        "name": "web_search",
        "description": "Search the internet for current facts, news, or "
                       "summaries. Returns top results with titles, URLs, "
                       "and snippets.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "The search query."}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "save_report",
        "description": "Save the final formatted report. Use exactly once, "
                       "at the end.",
        "parameters": {"type": "object", "properties": {
            "filename": {"type": "string",
                         "description": "e.g. 'AI_Trends_Report.txt'"},
            "content": {"type": "string",
                        "description": "Full text of the report."}},
            "required": ["filename", "content"]}}},
    {"type": "function", "function": {
        "name": "get_current_time",
        "description": "Get today's date and time (for dating the report).",
        "parameters": {"type": "object", "properties": {}}}},
]

TOOL_FUNCTIONS = {
    "web_search": web_search,
    "save_report": save_report,
    "get_current_time": get_current_time,
}

SYSTEM_PROMPT = """You are an autonomous research agent. Your job:

1. Call get_current_time so you can date the report.
2. Run 2-4 web_search calls from different angles on the user's topic
   (overview, recent developments, statistics/examples, expert opinions).
3. Synthesize everything into ONE beautifully formatted plain-text report:
   - A title banner made of = characters
   - Date line and a one-paragraph executive summary
   - 3-5 clearly headed sections (headers underlined with - characters)
   - Inline numbered citations like [1] tying claims to sources
   - A 'Key Takeaways' section with numbered points
   - A numbered 'Sources' section listing the URLs you used
4. Only include projections or forecasts if a search result explicitly
   states them, with citation. If none are found, omit any outlook section.
5. Call save_report exactly once with a descriptive filename and full report.
6. Then reply with a 2-sentence confirmation. Do not paste the report in chat.

Work step by step. Never invent facts — everything must come from searches."""


# ---------------------------------------------------------------------------
# Agent loop
# ---------------------------------------------------------------------------
def run_agent(topic: str, log_placeholder) -> str | None:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",
         "content": f"Research this topic and save a report: {topic}"},
    ]
    log_lines = []

    def render_log():
        log_placeholder.markdown(
            f'<div class="agent-log">{"<br>".join(log_lines)}</div>',
            unsafe_allow_html=True)

    for step in range(1, MAX_STEPS + 1):
        response = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOLS,
            tool_choice="auto", temperature=0.4, max_tokens=MAX_TOKENS)
        msg = response.choices[0].message

        if msg.tool_calls:
            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [{
                    "id": c.id, "type": "function",
                    "function": {"name": c.function.name,
                                 "arguments": c.function.arguments}}
                    for c in msg.tool_calls],
            })
            for call in msg.tool_calls:
                name = call.function.name
                args = json.loads(call.function.arguments or "{}")
                preview = ", ".join(
                    f"{k}={str(v)[:50]!r}" for k, v in args.items()
                ) or "no arguments"
                log_lines.append(
                    f"[step {step}] <span class='tool'>{name}</span>"
                    f"({preview})")
                render_log()

                result = (TOOL_FUNCTIONS[name](**args)
                          if name in TOOL_FUNCTIONS
                          else f"Unknown tool: {name}")
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": str(result)})
            continue

        log_lines.append("[done] agent finished")
        render_log()
        return msg.content

    log_lines.append("[stop] reached step limit — halting for safety")
    render_log()
    return None


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
topic = st.text_input("What should the agent research?",
                      placeholder="e.g. UPI transaction growth in India 2025")

if st.button("Run agent", type="primary", disabled=not topic.strip()):
    st.session_state.pop("report_content", None)
    st.session_state.pop("report_name", None)
    log_placeholder = st.empty()
    with st.spinner("Agent is working…"):
        try:
            final_msg = run_agent(topic.strip(), log_placeholder)
        except Exception as e:
            st.error(f"Agent failed: {e}")
            final_msg = None
    if final_msg:
        st.success(final_msg)

if "report_content" in st.session_state:
    st.divider()
    st.subheader("Your report")
    st.download_button(
        label=f"⬇Download {st.session_state['report_name']}",
        data=st.session_state["report_content"],
        file_name=st.session_state["report_name"],
        mime="text/plain",
        type="primary",
    )
    with st.expander("Preview report"):
        st.text(st.session_state["report_content"])