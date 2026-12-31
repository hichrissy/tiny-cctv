#!/usr/bin/env python3
"""Tiny CCTV helper.

Scans the process table for coding-agent CLIs and `caffeinate`, works out what each
agent is doing, and serves the result on http://127.0.0.1:47600/status.json for the
Tiny CCTV screensaver. Optionally starts the screensaver itself when caffeinate is
holding the Mac awake and nobody has touched it for a while.

Standard library only. Listens on loopback only.
"""
import argparse
import glob
import json
import os
import re
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 47600
HOME = os.path.expanduser("~")
CLAUDE_DIR = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude")

# kind, executable names, substrings looked for in the first few argv entries
AGENT_KINDS = [
    ("claude", ("claude",), ("@anthropic-ai/claude-code", "/.claude/local/")),
    ("codex", ("codex",), ("@openai/codex",)),
    ("gemini", ("gemini",), ("@google/gemini-cli",)),
    ("aider", ("aider",), ()),
    ("opencode", ("opencode",), ()),
    ("goose", ("goose",), ()),
    ("amp", ("amp",), ("@sourcegraph/amp",)),
    ("cursor", ("cursor-agent",), ()),
    ("copilot", ("copilot",), ("@github/copilot",)),
]
INTERPRETERS = {"node", "bun", "deno", "uv", "npx", "pipx"}


def run(cmd, timeout=4):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def parse_etime(s):
    days = 0
    if "-" in s:
        d, s = s.split("-", 1)
        days = int(d)
    parts = [int(p) for p in s.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return days * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def list_procs():
    procs = {}
    for line in run(["ps", "-axww", "-o", "pid=,ppid=,pcpu=,etime=,command="]).splitlines():
        f = line.split(None, 4)
        if len(f) < 5:
            continue
        try:
            procs[int(f[0])] = {"pid": int(f[0]), "ppid": int(f[1]), "cpu": float(f[2]),
                                "elapsed": parse_etime(f[3]), "cmd": f[4]}
        except ValueError:
            continue
    return procs


def classify(cmd):
    if ".app/Contents/" in cmd:          # desktop apps and their helpers are not CLI agents
        return None
    argv = cmd.split()
    if not argv:
        return None
    heads = [os.path.basename(argv[0]).lower()]
    if heads[0] in INTERPRETERS or re.match(r"python[\d.]*$", heads[0]):
        for a in argv[1:4]:
            if not a.startswith("-"):
                heads.append(os.path.basename(a).lower())
                break
    first = " ".join(argv[:3])
    for kind, names, needles in AGENT_KINDS:
        if any(h in names for h in heads) or any(n in first for n in needles):
            return kind
    return None


_cwd_cache = {}


def cwd_of(pid):
    if pid in _cwd_cache:
        return _cwd_cache[pid]
    cwd = None
    try:
        cwd = os.readlink("/proc/%d/cwd" % pid)                      # Linux
    except OSError:
        for line in run(["lsof", "-a", "-d", "cwd", "-p", str(pid), "-Fn"]).splitlines():
            if line.startswith("n"):                                    # macOS
                cwd = line[1:]
    if cwd:
        _cwd_cache[pid] = cwd
    return cwd


def first_line(s, n=120):
    s = " ".join(str(s or "").split())
    return s[:n]


def describe_tool(name, inp):
    inp = inp if isinstance(inp, dict) else {}
    base = lambda k: os.path.basename(str(inp.get(k) or "")) or "FILE"
    if name == "Bash":
        return "RUN: " + first_line(inp.get("description") or inp.get("command"))
    if name == "Read":
        return "READ " + base("file_path")
    if name in ("Edit", "MultiEdit"):
        return "EDIT " + base("file_path")
    if name == "Write":
        return "WRITE " + base("file_path")
    if name == "NotebookEdit":
        return "EDIT " + base("notebook_path")
    if name == "Grep":
        return "GREP " + first_line(inp.get("pattern"), 60)
    if name == "Glob":
        return "FIND " + first_line(inp.get("pattern"), 60)
    if name in ("Task", "Agent"):
        return "SUBAGENT: " + first_line(inp.get("description") or inp.get("prompt"))
    if name == "WebFetch":
        return "FETCH " + re.sub(r"^https?://([^/]+).*", r"\1", str(inp.get("url") or ""))
    if name == "WebSearch":
        return "SEARCH " + first_line(inp.get("query"), 60)
    if name == "TodoWrite":
        return "UPDATE TODO LIST"
    if name.startswith("mcp__"):
        p = name.split("__")
        return "MCP %s: %s" % (p[1], p[-1])
    return name


def read_transcript(path):
    """Last meaningful event of a Claude Code session transcript (.jsonl)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 262144))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    if size > 262144:
        lines = lines[1:]
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("isSidechain") or e.get("type") not in ("assistant", "user"):
            continue
        content = (e.get("message") or {}).get("content")
        if e["type"] == "assistant":
            items = content if isinstance(content, list) else []
            tools = [c for c in items if isinstance(c, dict) and c.get("type") == "tool_use"]
            if tools:
                return {"action": describe_tool(str(tools[-1].get("name")), tools[-1].get("input")),
                        "pending": str(tools[-1].get("name")), "done": False}
            texts = [c.get("text") for c in items if isinstance(c, dict) and c.get("type") == "text" and c.get("text")]
            if texts:
                return {"action": "SAID: " + first_line(texts[-1]), "pending": None, "done": True}
            return {"action": "THINKING", "pending": None, "done": False}
        if isinstance(content, str):
            return {"action": "THINKING ABOUT: " + first_line(content), "pending": None, "done": False}
        return {"action": "THINKING", "pending": None, "done": False}
    return None


def claude_session(pid):
    """Claude Code's own record of the session a process is running (name, session id)."""
    try:
        with open(os.path.join(CLAUDE_DIR, "sessions", "%d.json" % pid)) as fh:
            s = json.load(fh)
    except (OSError, ValueError):
        return None
    return s if isinstance(s, dict) and s.get("sessionId") else None


def transcript_title(path):
    """Latest title Claude Code gave the session, from the tail of its transcript."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 262144))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        if '"custom-title"' in line or '"ai-title"' in line:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            t = e.get("customTitle") or e.get("aiTitle")
            if t:
                return first_line(t, 60)
    return None


def descendants(pid, kids):
    out, stack = [], list(kids.get(pid, []))
    while stack:
        p = stack.pop()
        out.append(p)
        stack.extend(kids.get(p["pid"], []))
    return out


def collect():
    procs = list_procs()
    kids = {}
    for p in procs.values():
        kids.setdefault(p["ppid"], []).append(p)
    for pid in list(_cwd_cache):
        if pid not in procs:
            del _cwd_cache[pid]

    caf = [p for p in procs.values() if os.path.basename(p["cmd"].split()[0]) == "caffeinate"]
    flags = sorted({c for p in caf for a in p["cmd"].split()[1:] if re.match(r"-[dimsu]+$", a) for c in a[1:]})
    caffeinate = {"on": bool(caf), "flags": ("-" + "".join(flags)) if flags else "",
                  "since_secs": max([p["elapsed"] for p in caf], default=0)}

    found = {}
    for p in procs.values():
        k = classify(p["cmd"])
        if k:
            found[p["pid"]] = k
    # a wrapper and the process it spawns are one agent: keep the outermost
    def has_agent_ancestor(pid):
        seen, cur = set(), procs[pid]["ppid"]
        while cur in procs and cur not in seen:
            if cur in found:
                return True
            seen.add(cur)
            cur = procs[cur]["ppid"]
        return False

    agents, by_cwd = [], {}
    for pid, kind in found.items():
        if has_agent_ancestor(pid):
            continue
        p = procs[pid]
        desc = descendants(pid, kids)
        cwd = cwd_of(pid) or ""
        a = {"pid": pid, "kind": kind, "cwd": cwd, "project": os.path.basename(cwd.rstrip("/")) or "?",
             "cpu": round(p["cpu"] + sum(d["cpu"] for d in desc), 1), "elapsed_secs": p["elapsed"],
             "state": "idle", "action": "", "_desc": desc}
        agents.append(a)
        if kind == "claude":
            s = claude_session(pid)
            if s:                                            # exact match: no guessing by folder
                a["_sid"] = str(s["sessionId"])
                if s.get("name") and s.get("nameSource") != "derived":
                    a["project"] = first_line(s["name"], 60)
                else:
                    a["_untitled"] = True
        if kind == "claude" and cwd:
            by_cwd.setdefault(cwd, []).append(a)

    now = time.time()
    for cwd, group in by_cwd.items():
        d = os.path.join(CLAUDE_DIR, "projects", re.sub(r"[^A-Za-z0-9]", "-", cwd))
        files = sorted(glob.glob(os.path.join(d, "*.jsonl")), key=os.path.getmtime, reverse=True)
        group.sort(key=lambda a: -a["cpu"])
        known = {a: os.path.join(d, a_sid + ".jsonl") for a, a_sid in ((id(a), a.get("_sid")) for a in group) if a_sid}
        known = {k: v for k, v in known.items() if os.path.exists(v)}
        rest = [f for f in files if f not in known.values()]
        pairs = [(a, known[id(a)]) for a in group if id(a) in known]
        pairs += list(zip([a for a in group if id(a) not in known], rest))
        for a, path in pairs:
            tr = read_transcript(path)
            if tr:
                a["_tr"], a["_age"] = tr, now - os.path.getmtime(path)
            if a.get("_untitled"):
                a["project"] = transcript_title(path) or a["project"]

    for a in agents:
        tr, age, desc = a.pop("_tr", None), a.pop("_age", None), a.pop("_desc")
        a.pop("_sid", None), a.pop("_untitled", None)
        busy_kids = [d for d in desc if d["cpu"] >= 0.5]
        if tr:
            a["action"] = tr["action"]
            if age < 45 or a["cpu"] >= 5 or (tr["pending"] == "Bash" and busy_kids):
                a["state"] = "working"
            elif tr["pending"]:
                a["state"] = "waiting"                       # stalled on a tool: likely a permission prompt
                a["action"] = "NEEDS YOU? " + tr["action"]
            elif tr["done"]:
                a["state"] = "idle"
                a["action"] = "DONE. " + tr["action"]
            else:
                a["state"] = "working"
        else:
            a["state"] = "working" if a["cpu"] >= 3 else "idle"
            if busy_kids:
                top = max(busy_kids, key=lambda d: d["cpu"])
                a["action"] = "RUN: " + first_line(top["cmd"])
            else:
                a["action"] = "WORKING" if a["state"] == "working" else "WAITING FOR INPUT"
    order = {"working": 0, "waiting": 1, "idle": 2}
    agents.sort(key=lambda a: (order[a["state"]], a["kind"], a["project"]))
    saver_up = any(os.path.basename(p["cmd"].split()[0]) == "ScreenSaverEngine" for p in procs.values())
    return {"ts": int(now), "host": socket.gethostname().split(".")[0], "caffeinate": caffeinate,
            "agents": agents}, saver_up


def demo_status():
    t = int(time.time())
    step = t // 6
    acts = [
        ["RUN: pytest tests/api -x", "EDIT billing_service.py", "GREP def create_invoice", "READ models.py", "THINKING"],
        ["SUBAGENT: audit migration grants", "RUN: npm run build", "WRITE CampaignCard.tsx", "MCP supabase: list_tables"],
        ["RUN: cargo test --workspace", "EDIT parser.rs"],
    ]
    return {"ts": t, "host": "pixelbook", "caffeinate": {"on": True, "flags": "-i", "since_secs": 8047 + t % 3600},
            "agents": [
                {"pid": 101, "kind": "claude", "project": "mvp-backend", "state": "working", "cpu": 35 + step * 13 % 50,
                 "elapsed_secs": 5025 + t % 600, "action": acts[0][step % 5]},
                {"pid": 102, "kind": "claude", "project": "frontend", "state": "working", "cpu": 12 + step * 7 % 30,
                 "elapsed_secs": 1380 + t % 600, "action": acts[1][step % 4]},
                {"pid": 103, "kind": "codex", "project": "tokenizer", "state": "working", "cpu": 60 + step * 5 % 40,
                 "elapsed_secs": 412 + t % 600, "action": acts[2][step % 2]},
                {"pid": 104, "kind": "claude", "project": "infra", "state": "waiting", "cpu": 0.4,
                 "elapsed_secs": 9300 + t % 600, "action": "NEEDS YOU? RUN: terraform apply"},
                {"pid": 105, "kind": "gemini", "project": "docs-site", "state": "idle", "cpu": 0,
                 "elapsed_secs": 15120 + t % 600, "action": "DONE. SAID: All 14 pages rebuilt and links checked."},
            ]}


def hid_idle_secs():
    m = re.search(r'"HIDIdleTime" = (\d+)', run(["ioreg", "-c", "IOHIDSystem", "-d", "4"]))
    return int(m.group(1)) / 1e9 if m else None


class State:
    body = b'{"agents":[],"caffeinate":{"on":false}}'


def loop(args):
    fired = False
    while True:
        try:
            if args.demo:
                st, saver_up = demo_status(), True
            else:
                st, saver_up = collect()
            State.body = json.dumps(st).encode()           # ensure_ascii: safe to embed as a JS literal
            if args.autostart_after > 0 and not args.demo:
                idle = hid_idle_secs()
                if idle is None or idle < args.autostart_after:
                    fired = False
                elif st["caffeinate"]["on"] and not saver_up and not fired:
                    fired = True                            # once per idle spell
                    subprocess.Popen(["open", "-a", "ScreenSaverEngine"])
        except Exception as exc:                            # keep serving the last good status
            print("tinycctv: scan failed:", exc, flush=True)
        time.sleep(args.interval)


class Handler(BaseHTTPRequestHandler):
    index = b""

    def do_GET(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):          # refuse DNS-rebinding style requests
            self.send_error(403)
            return
        path = self.path.split("?")[0]
        if path == "/status.json":
            body, ctype = State.body, "application/json"
        elif path in ("/", "/index.html"):
            body, ctype = self.index, "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--interval", type=float, default=2.0, help="seconds between scans")
    ap.add_argument("--autostart-after", type=int, default=0, metavar="SECS",
                    help="start the screensaver after SECS of no input while caffeinate is running (0 = never)")
    ap.add_argument("--demo", action="store_true", help="serve made-up agents, for trying the look")
    ap.add_argument("--once", action="store_true", help="print one status and exit")
    args = ap.parse_args()
    if args.once:
        print(json.dumps(demo_status() if args.demo else collect()[0], indent=2))
        return
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "index.html"), os.path.join(here, "..", "build", "index.html")):
        if os.path.exists(cand):
            with open(cand, "rb") as fh:
                Handler.index = fh.read()
            break
    threading.Thread(target=loop, args=(args,), daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
