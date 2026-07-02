"""
Autonomous Research Agent (Sarvam AI edition)
=============================================
Give it a topic. It searches the web, synthesizes findings, and saves a
formatted .txt report to your Desktop — entirely on its own.
Powered by Sarvam-105B via the OpenAI-compatible chat completions API.

Tools the agent controls:
  1. web_search(query)          -> live facts from the internet (DuckDuckGo, free)
  2. write_file(filename, txt)  -> creates .txt files on your Desktop ONLY
  3. get_current_time()         -> today's date for report context

Safety design:
  - write_file is sandboxed to the Desktop folder
  - only .txt extensions are permitted
  - filenames are sanitized (no paths, no directory traversal)
  - the agent can never delete, move, or modify anything else

Setup (one time):
  pip install openai ddgs
  Set your API key (PowerShell):  $env:SARVAM_API_KEY = "your_key_here"
  (Keys at https://dashboard.sarvam.ai)

Run:
  python research_agent_sarvam.py
"""

import os
import re
import json
from datetime import datetime

from openai import OpenAI
from ddgs import DDGS

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL = "sarvam-105b"        # flagship; use "sarvam-30b" for a cheaper run
MAX_STEPS = 12               # hard cap so the agent can't loop forever
MAX_TOKENS = 4096            # Sarvam's default is 2048 — too small for reports
DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")

client = OpenAI(
    base_url="https://api.sarvam.ai/v1",
    api_key=os.environ.get("SARVAM_API_KEY", ""),
)


# ---------------------------------------------------------------------------
# TOOL 1: web_search
# ---------------------------------------------------------------------------
def web_search(query: str) -> str:
    """Search the web and return the top results as readable text."""
    try:
        results = list(DDGS().text(query, max_results=6))
    except Exception as e:
        return f"Search failed: {e}"
    if not results:
        return "No results found."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r.get('title', '')}\n"
                     f"    URL: {r.get('href', '')}\n"
                     f"    {r.get('body', '')}")
    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# TOOL 2: write_file  (sandboxed: Desktop only, .txt only)
# ---------------------------------------------------------------------------
def write_file(filename: str, content: str) -> str:
    """Save a text file to the Desktop. This is the ONLY write permission."""
    safe_name = os.path.basename(filename)                       # strip paths
    safe_name = re.sub(r"[^A-Za-z0-9 _\-\.]", "", safe_name).strip()
    if not safe_name:
        safe_name = "report"
    if not safe_name.lower().endswith(".txt"):
        safe_name += ".txt"

    path = os.path.join(DESKTOP, safe_name)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    except Exception as e:
        return f"Write failed: {e}"
    return f"Saved successfully to {path} ({len(content):,} characters)."


# ---------------------------------------------------------------------------
# TOOL 3: get_current_time
# ---------------------------------------------------------------------------
def get_current_time() -> str:
    """Return the current date and time in a human-friendly format."""
    return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


# ---------------------------------------------------------------------------
# Tool schemas the LLM sees (this is how it knows what powers it has)
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the internet for current facts, news, or "
                           "summaries on any topic. Returns top results with "
                           "titles, URLs, and snippets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string",
                              "description": "The search query."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Save a .txt file to the user's Desktop. Use this "
                           "exactly once, at the end, to save the final "
                           "formatted report.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string",
                                 "description": "File name, e.g. "
                                                "'AI_Trends_Report.txt'"},
                    "content": {"type": "string",
                                "description": "Full text of the report."},
                },
                "required": ["filename", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Get today's date and time (for dating the report).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

TOOL_FUNCTIONS = {
    "web_search": web_search,
    "write_file": write_file,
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
   - A 'Key Takeaways' section with numbered points
   - A 'Sources' section listing the URLs you used
4. Call write_file exactly once with a descriptive filename and the full report.
5. After the file is saved, reply with a 2-sentence confirmation of what you
   saved and where. Do not paste the whole report into chat.

Work step by step. Never invent facts — everything must come from your searches."""


# ---------------------------------------------------------------------------
# The agent loop: think -> act -> observe -> repeat
# ---------------------------------------------------------------------------
def run_agent(topic: str) -> None:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Research this topic and save a report: {topic}"},
    ]

    for step in range(1, MAX_STEPS + 1):
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.4,
            max_tokens=MAX_TOKENS,
        )
        msg = response.choices[0].message

        # Case 1: the agent wants to use tools
        if msg.tool_calls:
            # Rebuild the assistant turn as a plain dict — safest for
            # OpenAI-compatible third-party endpoints like Sarvam.
            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {
                            "name": c.function.name,
                            "arguments": c.function.arguments,
                        },
                    }
                    for c in msg.tool_calls
                ],
            })

            for call in msg.tool_calls:
                name = call.function.name
                args = json.loads(call.function.arguments or "{}")

                pretty_args = ", ".join(
                    f"{k}={str(v)[:60]!r}" for k, v in args.items()
                ) or "no arguments"
                print(f"  [step {step}] AGENT ACTION -> {name}({pretty_args})")

                if name in TOOL_FUNCTIONS:
                    result = TOOL_FUNCTIONS[name](**args)
                else:
                    result = f"Unknown tool: {name}"

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": str(result),
                })
            continue

        # Case 2: no tool calls -> the agent is done
        print("\n" + "=" * 60)
        print("AGENT FINISHED:")
        print(msg.content or "(no final message)")
        print("=" * 60)
        return

    print("\nReached the step limit — stopping for safety.")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not os.environ.get("SARVAM_API_KEY"):
        print("Missing SARVAM_API_KEY. In PowerShell, run:")
        print('  $env:SARVAM_API_KEY = "your_key_here"')
        raise SystemExit(1)

    print("=" * 60)
    print("  AUTONOMOUS RESEARCH AGENT  (Sarvam-105B)")
    print("  Reports are saved to:", DESKTOP)
    print("=" * 60)
    topic = input("\nWhat should I research? > ").strip()
    if topic:
        print(f"\nStarting autonomous research on: {topic}\n")
        run_agent(topic)
    else:
        print("No topic given. Exiting.")