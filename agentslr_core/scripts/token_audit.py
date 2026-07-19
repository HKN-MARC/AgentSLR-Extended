from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def _safe_get(obj: Any, path: list[str]) -> Any:
    cur = obj
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def iter_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield line_no, json.loads(line)
            except json.JSONDecodeError:
                yield line_no, {"__parse_error__": True, "__raw__": line}


def extract_usage(event: dict[str, Any]) -> dict[str, int] | None:
    """
    Supports traces written by `utils/openai_wrapper.py`:
      - event["response"]["usage"] (OpenAI compatible)
      - event["response"]["usage"]["prompt_tokens"/"completion_tokens"/"total_tokens"]
    """
    usage = _safe_get(event, ["response", "usage"])
    if not isinstance(usage, dict):
        return None

    out: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if isinstance(value, int):
            out[key] = value

    if out:
        if "total_tokens" not in out and {"prompt_tokens", "completion_tokens"} <= set(out):
            out["total_tokens"] = out["prompt_tokens"] + out["completion_tokens"]
        return out
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Sum token usage from reasoning_traces.jsonl files.")
    ap.add_argument(
        "--root",
        type=str,
        default="data",
        help="Root directory to scan (default: data).",
    )
    ap.add_argument(
        "--glob",
        type=str,
        default="**/reasoning_traces.jsonl",
        help="Glob pattern under --root (default: **/reasoning_traces.jsonl).",
    )
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()
    trace_files = sorted(root.glob(args.glob))
    if not trace_files:
        print(f"No trace files found under: {root} (glob: {args.glob})")
        return 2

    totals = Counter()
    by_file: dict[str, Counter] = {}
    missing_usage = 0
    parse_errors = 0

    for trace_path in trace_files:
        file_totals = Counter()
        for _, event in iter_jsonl(trace_path):
            if event.get("__parse_error__"):
                parse_errors += 1
                continue
            usage = extract_usage(event)
            if usage is None:
                missing_usage += 1
                continue
            file_totals.update(usage)
        by_file[str(trace_path)] = file_totals
        totals.update(file_totals)

    print("=== Token usage totals (sum of usage fields) ===")
    print(f"trace_files: {len(trace_files)}")
    print(f"prompt_tokens: {totals.get('prompt_tokens', 0)}")
    print(f"completion_tokens: {totals.get('completion_tokens', 0)}")
    print(f"total_tokens: {totals.get('total_tokens', 0)}")
    print(f"events_missing_usage: {missing_usage}")
    print(f"json_parse_errors: {parse_errors}")
    print()

    print("=== Per-file totals ===")
    for path, c in sorted(by_file.items(), key=lambda kv: kv[0]):
        if not c:
            continue
        print(
            f"{path}: total={c.get('total_tokens', 0)} "
            f"(prompt={c.get('prompt_tokens', 0)}, completion={c.get('completion_tokens', 0)})"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

