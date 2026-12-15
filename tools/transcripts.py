#!/usr/bin/env python3
"""Read Claude Code session transcripts (*.jsonl) as evidence.

    transcripts.py sessions  PATH...   per file: span, lines, size, models, versions
    transcripts.py dump      PATH...   readable text of every event, merged by time
    transcripts.py humans    PATH...   what people typed, without tool results
    transcripts.py tools     PATH...   tool-call counts; --match lists matching calls
    transcripts.py synthetic PATH...   synthetic messages (API errors, usage limits) by day

PATH is a transcript or a directory searched recursively for *.jsonl, e.g.
~/.claude/projects or ~/.claude/projects/<one project's folder>.
--since/--until bound by event timestamp (ISO, UTC, compared as text).

A transcript can hold anything a session printed, credentials included: dump
to a file only where it may stay.
"""

import argparse
import collections
import json
import os
import re
import signal
import sys
from pathlib import Path


def files(paths):
    out = []
    for p in paths:
        p = Path(p).expanduser()
        if p.is_dir():
            out.extend(sorted(p.rglob("*.jsonl")))
        elif p.exists():
            out.append(p)
        else:
            sys.exit(f"no such path: {p}")
    return out


def events(path):
    with open(path, errors="replace") as f:
        for number, line in enumerate(f):
            try:
                yield number, json.loads(line)
            except json.JSONDecodeError:
                continue


def windowed(args):
    for path in files(args.paths):
        for number, d in events(path):
            ts = d.get("timestamp") or ""
            if args.since and ts < args.since or args.until and ts > args.until:
                continue
            yield path, number, ts, d


def blocks(d):
    m = d.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return [x for x in c or [] if isinstance(x, dict)]


def model(d):
    m = d.get("message")
    return m.get("model") if isinstance(m, dict) else None


def cmd_sessions(args):
    print("first                last                 lines    KiB  sidechain  file  models  versions")
    rows = []
    for path in files(args.paths):
        first = last = None
        lines = side = 0
        models = collections.Counter()
        versions = set()
        for number, d in events(path):
            lines += 1
            ts = d.get("timestamp")
            if ts:
                first = first or ts
                last = ts
            if model(d):
                models[model(d)] += 1
            side += bool(d.get("isSidechain"))
            if d.get("version"):
                versions.add(d["version"])
        rows.append((first or "", last or "", lines, os.path.getsize(path) // 1024, side, path, dict(models), sorted(versions)))
    for r in sorted(rows):
        print(f"{r[0][:19]:20} {r[1][:19]:20} {r[2]:6} {r[3]:6} {r[4]:10}  {r[5]}  {r[6]}  {r[7]}")


def render(d, args):
    t = d.get("type")
    if t == "assistant":
        for x in blocks(d):
            if x.get("type") == "text" and x["text"].strip():
                yield f"A: {x['text']}"
            elif x.get("type") == "thinking" and args.thinking:
                yield f"THINK: {x.get('thinking', '')[:args.call_chars]}"
            elif x.get("type") == "tool_use":
                inp = x.get("input") or {}
                name = x.get("name")
                if name == "Bash":
                    s = inp.get("command", "")
                elif name in ("Edit", "Write"):
                    s = inp.get("file_path", "") + " | " + str(inp.get("new_string", inp.get("content", "")))
                elif name == "Read":
                    s = inp.get("file_path", "")
                else:
                    s = json.dumps(inp)
                yield f"TOOL {name}: {s[:args.call_chars]}"
    elif t == "user":
        origin = (d.get("origin") or {}).get("kind")
        for x in blocks(d):
            if x.get("type") == "tool_result":
                c = x.get("content")
                if isinstance(c, list):
                    c = " ".join(y.get("text", "") for y in c if isinstance(y, dict))
                yield f"RESULT: {str(c)[:args.result_chars]}"
            elif x.get("type") == "text":
                yield f"USER({origin}): {x['text'][:2500]}"


def cmd_dump(args):
    out = []
    for path, number, ts, d in windowed(args):
        for line in render(d, args):
            out.append((ts, path.stem[:8], number, line))
    out.sort(key=lambda r: r[0])
    for ts, stem, number, line in out:
        print(f"[{stem}:{number} {ts[:19]}] {line}")


def cmd_humans(args):
    count = 0
    for path, number, ts, d in sorted(windowed(args), key=lambda r: r[2]):
        if d.get("type") != "user" or d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
            continue
        parts = blocks(d)
        if any(x.get("type") == "tool_result" for x in parts):
            continue
        text = " ".join(x.get("text", "") for x in parts if x.get("type") == "text").strip()
        if not text:
            continue
        origin = (d.get("origin") or {}).get("kind") or "-"
        if args.typed and origin != "human":
            continue
        count += 1
        print(f"{ts[:19]} {path.stem[:8]}:{number} {origin}: {text[:args.chars]!r}")
    print(f"\n{count} messages")


def cmd_tools(args):
    counts = collections.Counter()
    first = {}
    matches = []
    pattern = re.compile(args.match) if args.match else None
    for path, number, ts, d in windowed(args):
        if d.get("type") != "assistant":
            continue
        for x in blocks(d):
            if x.get("type") != "tool_use":
                continue
            name = x.get("name")
            counts[name] += 1
            first.setdefault(name, ts)
            first[name] = min(first[name], ts)
            if pattern:
                s = json.dumps(x.get("input"))
                if pattern.search(name) or pattern.search(s):
                    matches.append((ts, path.stem[:8], name, s[:args.call_chars]))
    if pattern:
        for m in sorted(matches):
            print(f"{m[0][:16]} {m[1]} {m[2]} {m[3]}")
        print(f"\n{len(matches)} matching calls")
        return
    for name, n in counts.most_common(args.top):
        print(f"{n:7} {name}  first {first[name][:10]}")
    print(f"{sum(counts.values()):7} total")


def cmd_synthetic(args):
    counts = collections.Counter()
    for path, number, ts, d in windowed(args):
        if model(d) == "<synthetic>":
            text = " ".join(x.get("text", "") for x in blocks(d)) or json.dumps(d["message"].get("content"))
            counts[(ts[:10], text[:args.chars].replace("\n", " "))] += 1
    for (day, text), n in sorted(counts.items()):
        print(f"{day} {n:5}  {text}")


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    commands = {"sessions": cmd_sessions, "dump": cmd_dump, "humans": cmd_humans,
                "tools": cmd_tools, "synthetic": cmd_synthetic}
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=commands)
    p.add_argument("paths", nargs="+")
    p.add_argument("--since", help="ISO UTC lower bound on event timestamps")
    p.add_argument("--until", help="ISO UTC upper bound on event timestamps")
    p.add_argument("--chars", type=int, default=300, help="text kept per message (humans, synthetic)")
    p.add_argument("--call-chars", type=int, default=400, help="text kept per tool call (dump, tools)")
    p.add_argument("--result-chars", type=int, default=300, help="text kept per tool result (dump)")
    p.add_argument("--thinking", action="store_true", help="include thinking blocks in dump")
    p.add_argument("--typed", action="store_true", help="humans: only messages with origin kind 'human'")
    p.add_argument("--match", help="tools: regex over tool name and input; list matching calls")
    p.add_argument("--top", type=int, default=40, help="tools: how many names to list")
    args = p.parse_args()
    commands[args.command](args)


if __name__ == "__main__":
    main()
