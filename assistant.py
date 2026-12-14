"""Campaign assistant - a command-line chat over the dashboard data.

Run:      python assistant.py
Commands: /refresh [path/to/new_workbook.xlsx]   reload data (optionally swap in a new workbook first)
          /quit
"""
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

try:                                   # read keys and settings from a .env file, if present
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src import config as C
from src.query import TOOLS, DataStore, run_tool

PROVIDER = os.getenv("ASSISTANT_PROVIDER", "gemini")

PROVIDERS = {
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "key_env": "GEMINI_API_KEY", "model": "gemini-3.5-flash"},
}
MODEL = os.getenv("ASSISTANT_MODEL", PROVIDERS[PROVIDER]["model"])
MAX_TOOL_ROUNDS = 8        # safety limit on tool calls per question
LOG_DIR = Path("logs")


SYSTEM = f"""You answer questions about catalog mailing campaign performance.

Rules:
- Get every number from the tools. Never estimate or calculate numbers that a tool can return.
- Use these definitions (the same as the dashboard): Month = calendar month of mail_date.
  Net P/L per 1,000 mailed = sum(net_pl) / sum(mailed) x 1,000. Orders per 1,000 = sum(gross_orders) /
  sum(mailed) x 1,000. Rank segments only where meets_threshold is true (named, >= {C.SEGMENT_MIN_MAILED:,}
  mailed after filters, checked separately for each month).
- Follow-ups: keep the filters (months, brands, categories, segments, list sources) from the previous
  question unless the user changes or clears them. Say which filters you carried forward.
- End every answer with one line: "Period: ... | Filters: ... | Based on: <tool names>".
- If a tool returns coverage_notes, tell the user what they mean for the answer. If the data cannot
  answer the question (missing month, no rows, missing response records, segment under the threshold),
  say so plainly instead of guessing.
- When recommending an action, give its rate AND its mailed volume, the total Net P/L, and what still
  needs checking.
- Keep answers short: a few sentences or a small table.
"""


API_TOOLS = []
for t in TOOLS:
    fn = {"name": t["name"], "description": t["description"]}
    if t["input_schema"].get("properties"):          # tools with no inputs get no schema
        fn["parameters"] = t["input_schema"]
    API_TOOLS.append({"type": "function", "function": fn})


# ------------------------------------------------------------------ printing
def show_tool_call(name, args, result):
    print(f"\n  ┌─ TOOL CALL: {name}")
    print(f"  │  parameters: {json.dumps(args)}")
    print("  │  returned:")
    for line in format_result(result).splitlines():
        print(f"  │    {line}")
    print("  └─")


def format_result(result: dict) -> str:
    """Readable version of the tool result for the screen. The model gets the full JSON."""
    parts = []
    for key in ("period", "filters", "group_by", "loaded_at", "files_changed", "note", "error"):
        if key in result:
            parts.append(f"{key}: {result[key]}")
    if result.get("totals"):
        parts.append(f"totals: {json.dumps(result['totals'])}")
    for key in ("rows", "by_month", "biggest_list_source_changes", "biggest_segment_changes"):
        if result.get(key):
            parts.append(f"{key}:")
            with pd.option_context("display.width", 200, "display.max_columns", 30):
                parts.append(pd.DataFrame(result[key]).to_string(index=False))
    for key in ("coverage_before", "coverage_after", "failed_checks", "months", "brands",
                "categories", "list_sources"):
        if key in result:
            parts.append(f"{key}: {result[key]}")
    for n in result.get("coverage_notes", []):
        parts.append(f"COVERAGE: {n}")
    return "\n".join(parts) if parts else json.dumps(result)[:2000]


# ------------------------------------------------------------------ one question
def ask(client, store, messages, log):
    """Send the chat, run any tools the model asks for, repeat until it answers."""
    for _ in range(MAX_TOOL_ROUNDS):
        response = client.chat.completions.create(model=MODEL, messages=messages,
                                                  tools=API_TOOLS, tool_choice="auto")
        msg = response.choices[0].message

        if not msg.tool_calls:                       # a normal answer -> done
            text = msg.content or ""
            messages.append({"role": "assistant", "content": text})
            print(f"\nAssistant: {text}\n")
            log.write(f"\n**Assistant:** {text}\n")
            return text

        # Keep the model's tool request in the history (exactly as returned).
        messages.append(msg.model_dump(exclude_none=True))
        for call in msg.tool_calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
                result = run_tool(store, name, args)
            except Exception as e:                   # report errors to the model, don't crash
                args, result = {}, {"error": str(e)}
            show_tool_call(name, args, result)
            log.write(f"\n```\nTOOL CALL {name} {json.dumps(args)}\n{format_result(result)}\n```\n")
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result, default=str)})

    text = "Stopped: too many tool calls for one question. Try asking more specifically."
    print(f"\nAssistant: {text}\n")
    messages.append({"role": "assistant", "content": text})
    return text


# ------------------------------------------------------------------ /refresh
def refresh(store, arg):
    """Normal workflow: archive the current workbook, copy the replacement in, reload."""
    if arg:
        src = Path(arg.strip().strip('"'))
        if not src.exists():
            print(f"  File not found: {src}")
            return None
        name = src.name.lower()
        target = next((Path(p) for key, p in (("result", C.RESULTS_PATH), ("response", C.RESPONSE_PATH),
                                              ("catalog", C.CATALOG_PATH)) if key in name), None)
        if target is None:
            print("  File name must contain 'results', 'response' or 'catalog'.")
            return None
        archive = Path("data/archive")
        archive.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if target.exists():
            shutil.copy2(target, archive / f"{stamp}_{target.name}")
        shutil.copy2(src, target)
        print(f"  Copied {src.name} -> {target} (old version saved in data/archive/)")
    store.load()
    print(f"  Data reloaded at {store.loaded_at}. Rows: {len(store.base):,}")
    return (f"[Data was refreshed at {store.loaded_at}"
            + (f" from replacement workbook {Path(arg).name}" if arg else "")
            + ". Call what_changed before answering questions about what changed.]")


# ------------------------------------------------------------------ main loop
def make_client():
    try:
        from openai import OpenAI
    except ImportError:
        sys.exit("Install the library first: pip install openai")
    cfg = PROVIDERS[PROVIDER]
    key = os.getenv(cfg["key_env"]) if cfg["key_env"] else "ollama"
    if not key:
        sys.exit(f"Set {cfg['key_env']} first")
    return OpenAI(api_key=key, base_url=cfg["base_url"])


def main():
    client = make_client()
    if "--list-models" in sys.argv:                  # handy if the default model name changes
        for m in client.models.list():
            print(m.id)
        return

    store = DataStore()
    messages = [{"role": "system", "content": SYSTEM}]
    pending_note = ""
    LOG_DIR.mkdir(exist_ok=True)
    log_path = LOG_DIR / f"session_{datetime.now():%Y%m%d_%H%M%S}.md"

    print(f"Campaign assistant ({PROVIDER}: {MODEL}). Data loaded at {store.loaded_at}, "
          f"{len(store.base):,} rows.")
    print("Ask a question, or type /refresh [workbook.xlsx] or /quit.\n")

    with open(log_path, "w", encoding="utf-8") as log:
        while True:
            try:
                q = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q:
                continue
            if q == "/quit":
                break
            if q.startswith("/refresh"):
                note = refresh(store, q[len("/refresh"):].strip())
                if note:
                    pending_note = note
                    log.write(f"\n_{note}_\n")
                continue
            log.write(f"\n**You:** {q}\n")
            start = len(messages)
            messages.append({"role": "user", "content": f"{pending_note}\n{q}".strip()})
            try:
                ask(client, store, messages, log)
                pending_note = ""
            except Exception as e:
                print(f"  API error: {e}")
                del messages[start:]  # drop the unanswered turn so the chat can continue
            log.flush()
    print(f"Transcript saved to {log_path}")


if __name__ == "__main__":
    main()
