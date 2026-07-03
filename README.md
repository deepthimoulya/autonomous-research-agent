# Autonomous Research Agent 

**Live demo: https://autonomous-research-agent-hwya9ut3rrpuyfwjgocjpu.streamlit.app/**

An LLM agent that researches any topic on the live web and produces a formatted, citation-grounded `.txt` report — **entirely on its own**. Built on **Sarvam-105B** via Sarvam AI's OpenAI-compatible chat completions API.

Type a topic. The agent decides what to search, runs multiple searches from different angles, synthesizes the findings with inline citations, and hands you the report. No human in the loop after Enter.

```
What should the agent research? > UPI transaction growth in India 2025

  [step 1] AGENT ACTION -> get_current_time(no arguments)
  [step 2] AGENT ACTION -> web_search(query='UPI transaction volume India 2025')
  [step 3] AGENT ACTION -> web_search(query='UPI growth statistics NPCI 2025')
  [step 4] AGENT ACTION -> web_search(query='UPI market impact digital payments India')
  [step 5] AGENT ACTION -> save_report(filename='UPI_Transaction_Growth_India_2025.txt', ...)

AGENT FINISHED: Report ready for download.
```

---

## Why this project

Most LLM demos generate text into a chat box. This agent **takes actions** — it fetches live data and produces real artifacts. The interesting engineering problems are not in the prompt; they are in the **agent loop, tool permissions, and output evaluation**, which is what this repo demonstrates.

## Two versions, one agent core

| | `research_agent.py` (CLI) | `app.py` (deployed web app) |
|---|---|---|
| Output | Writes `.txt` directly to your Desktop | Browser download button |
| Progress | Console `AGENT ACTION` log | Live styled action log in the page |
| Run it | Locally with Python | [Click the demo link](https://autonomous-research-agent-hwya9ut3rrpuyfwjgocjpu.streamlit.app/) |

The agent loop, tools, and safety design are identical — only the input/output layer adapts to the environment.

## How it works — the agent loop

The LLM never executes anything itself. Each cycle:

```
┌─────────────────────────────────────────────────┐
│  1. THINK   Model sees conversation + tool list │
│  2. ACT     Model requests a tool call (JSON)   │
│  3. EXECUTE Python runs the tool locally        │
│  4. OBSERVE Result is appended to the history   │
│  5. REPEAT  ...until the model stops requesting │
│             tools, or MAX_STEPS is reached      │
└─────────────────────────────────────────────────┘
```

This is the same think → act → observe pattern used by production agent frameworks — implemented here in ~250 lines with no framework, so every moving part is visible.

## The agent's three tools

| Tool | Power | Constraint |
|------|-------|------------|
| `web_search(query)` | Live web results via DuckDuckGo (free, no key) | Read-only |
| `save_report` / `write_file` | Produces the report file | `.txt` only; CLI version jailed to Desktop |
| `get_current_time()` | Today's date for report context | Read-only |

## Safety design (scoped permissions)

The agent has exactly one write capability, and it is sandboxed:

- **Directory jail** — `os.path.basename()` strips any path components, so `../../etc/passwd` or `..\..\Windows\system32\x` cannot escape the target folder (tested).
- **Extension allowlist** — filenames are forced to end in `.txt`; no executables, no scripts.
- **Filename sanitization** — only letters, digits, spaces, dashes, underscores survive.
- **Step budget** — `MAX_STEPS = 12` hard-caps the loop so a confused model cannot spin forever burning API credits.

Principle: give an agent the *minimum* capability the task needs, then constrain even that.

## Evaluation & known limitations

I tested the agent on an easy topic (friendship & mental health) and a data-heavy one (UPI transaction growth in India, 2025), then audited the outputs against their cited sources.

**Finding: hallucination concentrates in uncited, forward-looking claims.**
Sections grounded in search results carried accurate figures with inline citations (`[1][3][6]`). But the "Future Outlook" section — the only one with *no* citations — contained projections ("300 billion transactions by 2028") phrased as analyst forecasts that no retrieved source actually stated. The model obeyed "never invent facts" exactly up to the point where the search data ran out, then extrapolated.

**Guardrail added:** the system prompt now requires that any projection or forecast be explicitly present in a search result and cited — otherwise the section is omitted.

Remaining known limitations:
- Search snippets only — the agent does not fetch full articles, so depth is bounded by result summaries.
- Single-shot synthesis — no self-review pass to cross-check figures between sections.
- DuckDuckGo result quality varies by topic; niche queries may return thin sources.

## Run it locally

```powershell
pip install -r requirements.txt

# Sarvam API key from https://dashboard.sarvam.ai
$env:SARVAM_API_KEY = "your_key_here"

# CLI version (saves report to your Desktop)
python research_agent.py

# Web version (browser UI at localhost:8501)
python -m streamlit run app.py
```

**Config knobs** (top of each script):
- `MODEL` — `sarvam-105b` (flagship, 128K context) or `sarvam-30b` (cheaper)
- `MAX_TOKENS = 4096` — Sarvam's default is 2048, which silently truncates long reports
- `MAX_STEPS = 12` — agent loop budget

## Deployment

Deployed on **Streamlit Community Cloud**, auto-built from this repo. The API key lives in Streamlit's encrypted secrets — never in code. Config loading falls back gracefully: platform secrets in the cloud, environment variable locally.

## Debugging notes from the field

Real issues hit during development, each worth knowing:

1. **`ConnectTimeout` before any API response** — the request never reached Sarvam's servers. Root cause: JioFiber's default DNS failing to resolve the API endpoint. Fix: switch to public DNS (`8.8.8.8` / `1.1.1.1`) and `ipconfig /flushdns`. Lesson: when an agent fails, first identify *which layer* failed — model, API, environment, or network.
2. **`ModuleNotFoundError` with packages installed** — multiple Python installations on Windows; the `streamlit` command launched a different interpreter than pip installed into. Fix: `python -m streamlit run app.py` to pin one environment.
3. **Truncated reports** — Sarvam's 2048-token default `max_tokens` cut reports mid-sentence with no error. Fix: set it explicitly.
4. **Cloud deploy couldn't find dependencies** — the requirements file was named `Requirements .txt`. Deployment platforms are convention-driven: it must be exactly `requirements.txt`.

## Tech stack

- **LLM:** Sarvam-105B (tool calling via OpenAI-compatible `/v1/chat/completions`)
- **SDK:** `openai` Python client pointed at `https://api.sarvam.ai/v1`
- **Search:** `ddgs` (DuckDuckGo, keyless)
- **UI & hosting:** Streamlit + Streamlit Community Cloud
- **Runtime:** Python 3.14

## Roadmap

- [ ] Multilingual reports (Kannada/Hindi) — leveraging Sarvam's native Indic strength
- [ ] Full-article fetching for deeper synthesis
- [ ] Self-review pass: agent re-reads its own report and flags uncited claims
- [ ] `--daily-briefing` mode on Windows Task Scheduler (fixed topics, auto-run each morning)


---

*Built by Deepthi Moulya V M — exploring agent design, tool permissioning, and LLM output evaluation. Part of a portfolio focused on technical program and product management.*
