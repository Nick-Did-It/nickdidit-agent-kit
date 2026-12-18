#!/usr/bin/env python3
"""macOS render queue: run one heavy local render at a time, pause the rest, resume oldest first.

Designed for 16 GB Apple Silicon Macs running background Blender, ffmpeg, or demucs renders
alongside coding agents so concurrent jobs do not thrash swap or trigger kernel panics.

Heavy jobs fall into two classes:
- Pausable: background Blender (`-b`/`--background`), `ffmpeg` (past a 3-minute grace period so
  quick probes and short exports finish), and `demucs`. Newer jobs are paused (`SIGSTOP`, `ps` stat
  `T`) while another heavy job runs, and resumed (`SIGCONT`) oldest first when the slot clears.
- Held: browser and script renders (`render*.py`, `render*.mjs`/`js`, `remotion render`,
  `hyperframes render`). They occupy the slot so pausable jobs wait behind them, but are never
  paused themselves because browser watchdogs and Playwright timeouts can fail after a long stop.

Process grouping:
- A job is the topmost heavy process plus all of its descendants, so a script's own ffmpeg or
  headless Chrome moves together.
- When 2+ top-level heavy processes exist, `lsof` joins processes connected by a real pipe (shell
  pipelines or a relay script piping one ffmpeg's stdout into another ffmpeg's stdin) into one job
  so pausing one end never deadlocks the other.

State files live in $RENDER_QUEUE_DIR (default: ~/.render-queue). Uses Python 3.9+ stdlib only.
"""
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

STATE_DIR = Path(os.environ.get("RENDER_QUEUE_DIR", str(Path.home() / ".render-queue")))
LOG = STATE_DIR / "render-queue.log"
LOCK = STATE_DIR / "heavy-job.lock"
QUICK_LOCK = STATE_DIR / "quick-job.lock"
STATUS = STATE_DIR / "status.json"
TICK_LOCK = STATE_DIR / "tick.lock"

GRACE = int(os.environ.get("RENDER_QUEUE_GRACE", "180"))  # seconds before ffmpeg is managed
CAP_SLACK = 15  # seconds past a quick job's cap before big renders resume
EXEMPT = tuple(x for x in os.environ.get("RENDER_QUEUE_EXEMPT", "render-queue-test-").split(",") if x)
PYTHON = re.compile(r"^(python[0-9.]*|Python)$")
SCRIPT = re.compile(r"^render[^/]*\.(py|mjs|cjs|js)$")
OWN_NAMES = ("render_queue.py",)
LSOF = "/usr/sbin/lsof" if os.path.exists("/usr/sbin/lsof") else "lsof"
STDIN = ("-", "pipe:", "pipe:0", "fd:0", "/dev/stdin", "/dev/fd/0")
STDOUT = ("-", "pipe:", "pipe:1", "fd:1", "/dev/stdout", "/dev/fd/1")


class Proc:
    def __init__(self, pid, ppid, stat, age, cmd):
        self.pid, self.ppid, self.stat, self.age, self.cmd = pid, ppid, stat, age, cmd

    @property
    def stopped(self):
        return self.stat.startswith("T")


class Job:
    def __init__(self, top, members, kind, guarded=False, tops=None, quick=False, info=None):
        self.top, self.members, self.kind, self.guarded = top, members, kind, guarded
        self.tops = tops or [top]
        self.quick = quick
        self.info = info or {}

    @property
    def overrun(self):
        if self.info.get("overrun") or (self.quick and self.top.stopped):
            return True
        try:
            cap, at = float(self.info.get("cap") or 0), float(self.info.get("ready_at") or 0)
        except (TypeError, ValueError):
            return False
        return bool(self.quick and cap > 0 and at > 0 and time.time() > at + cap + CAP_SLACK)

    @property
    def exempt(self):
        return self.kind == "exempt"

    @property
    def age(self):
        return self.top.age

    @property
    def paused(self):
        return bool(self.members) and all(p.stopped for p in self.members)

    @property
    def has_stopped(self):
        return any(p.stopped for p in self.members)

    @property
    def has_running(self):
        return any(not p.stopped for p in self.members)

    @property
    def held(self):
        return self.kind == "held"

    def name(self):
        if self.info.get("job"):
            return self.info["job"]
        return short_name(self.tops[0].cmd)

    def label(self):
        piped = f" (piped with {', '.join(str(t.pid) for t in self.tops[1:])})" if len(self.tops) > 1 else ""
        return f"{self.top.pid}: {self.top.cmd[:140]}{piped}"


def secs(etime):
    d, _, rest = etime.rpartition("-")
    parts = [int(x) for x in rest.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts
    return (int(d) if d else 0) * 86400 + h * 3600 + m * 60 + s


def parse_ps(text):
    procs = {}
    for line in text.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        pid, ppid, stat, etime, cmd = parts
        try:
            p = Proc(int(pid), int(ppid), stat, secs(etime), cmd)
        except ValueError:
            continue
        if not p.stat.startswith("Z"):
            procs[p.pid] = p
    return procs


def snapshot():
    out = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,stat=,etime=,command="],
        capture_output=True, text=True, errors="replace",
    ).stdout
    return parse_ps(out)


def first_script(args):
    for a in args:
        if a == "-m":
            return None
        if not a.startswith("-"):
            return a
    return None


def short_name(cmd):
    args = cmd.split()
    if not args:
        return "?"
    exe = os.path.basename(args[0])
    for a in args[1:]:
        if a.endswith(".blend"):
            return os.path.basename(a)
    if exe == "ffmpeg" and len(args) > 1 and args[-1] not in STDOUT:
        return "ffmpeg " + os.path.basename(args[-1])
    script = first_script(args[1:])
    if script and (PYTHON.match(exe) or exe in ("node", "bun", "deno")):
        return os.path.basename(script or exe)
    return exe


def kind(cmd):
    k = _kind(cmd)
    if k and any(m in cmd for m in EXEMPT):
        return "exempt"
    return k


def _kind(cmd):
    args = cmd.split()
    if not args:
        return None
    exe = args[0]
    name = os.path.basename(exe)
    rest = args[1:]
    if exe.endswith("Blender.app/Contents/MacOS/Blender") or name == "blender":
        return "pause" if ("-b" in rest or "--background" in rest) else None
    if name == "ffmpeg":
        return "pause"
    if name == "demucs" or (PYTHON.match(name) and "demucs" in rest[:3] and "-m" in rest[:2]):
        return "pause"
    if PYTHON.match(name) or name in ("node", "bun", "deno"):
        script = first_script(rest)
        base = os.path.basename(script) if script else ""
        if base in OWN_NAMES:
            return None
        if SCRIPT.match(base):
            return "held"
        if "render" in rest and any("remotion" in a or "hyperframes" in a for a in rest[:4]):
            return "held"
    return None


def children_map(procs):
    kids = {}
    for p in procs.values():
        kids.setdefault(p.ppid, []).append(p.pid)
    return kids


def descendants(pid, kids):
    out, todo = [], list(kids.get(pid, []))
    while todo:
        c = todo.pop()
        out.append(c)
        todo.extend(kids.get(c, []))
    return out


def read_json(path, tries=2):
    for n in range(tries):
        try:
            text = Path(path).read_text(encoding="utf-8")
            return json.JSONDecoder().raw_decode(text.lstrip())[0] if text.strip() else {}
        except ValueError:
            if n + 1 < tries:
                time.sleep(0.02)
    raise ValueError(f"unreadable {path}")


def lock_info(procs, path=LOCK):
    """Read an optional wrapper lock JSON ({pid, cmd_pid?, job?, waiting?, cap?, ready_at?})."""
    try:
        data = read_json(path)
        pid = int(data.get("pid", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return data if pid in procs else None


def run_lsof(pids, timeout=5):
    if not pids:
        return ""
    try:
        r = subprocess.run(
            [LSOF, "-nPw", "-p", ",".join(str(p) for p in pids), "-F", "pfdtn"],
            capture_output=True, text=True, errors="replace", timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0 and not r.stdout:
        return None
    return r.stdout


def parse_lsof(text):
    out, files, pid, cur = {}, [], None, None
    for line in text.splitlines():
        if not line:
            continue
        tag, val = line[0], line[1:]
        if tag == "p":
            cur = None
            try:
                pid = int(val)
            except ValueError:
                pid = None
            if pid is not None:
                out.setdefault(pid, [])
        elif tag == "f":
            cur = {"pid": pid, "f": val} if pid is not None else None
            if cur:
                files.append(cur)
        elif cur and tag in "tdn":
            cur[tag] = val
    for f in files:
        peer = f.get("n", "")
        if f.get("t") == "PIPE" and f.get("d") and peer.startswith("->"):
            out[f["pid"]].append((f["f"], f["d"], peer[2:]))
    return out


def reads_stdin(cmd):
    args = cmd.split()
    return any(a == "-i" and b in STDIN for a, b in zip(args, args[1:]))


def writes_stdout(cmd):
    args = cmd.split()
    return bool(args) and "ffmpeg" in os.path.basename(args[0]) and args[-1] in STDOUT


def pipe_links(tops, procs, lsof=None):
    """Return {(a, b)} pairs of top-level heavy PIDs connected by a pipe, or None on lsof failure."""
    lsof = run_lsof if lsof is None else lsof
    kids = children_map(procs)
    pids = set(tops)
    for t in tops:
        pp = procs[t].ppid if t in procs else 0
        if pp in procs and pp not in (0, 1):
            pids.add(pp)
            pids.update(kids.get(pp, []))
    text = lsof(sorted(pids))
    if text is None:
        return None
    pipes = parse_lsof(text)
    holders = {}
    for pid, ends in pipes.items():
        for fd, end, _ in ends:
            holders.setdefault(end, set()).add((pid, fd))
    top_set, links = set(tops), set()

    def pair(a, b):
        links.add((min(a, b), max(a, b)))

    for a in tops:
        for _, _, peer in pipes.get(a, []):
            for b, _ in holders.get(peer, ()):
                if b != a and b in top_set:
                    pair(a, b)
    for b in tops:
        if b not in procs or not reads_stdin(procs[b].cmd):
            continue
        for fd, _, writer in pipes.get(b, []):
            if fd != "0":
                continue
            for p, _ in holders.get(writer, ()):
                if p == b:
                    continue
                for _, _, peer in pipes.get(p, []):
                    for a, afd in holders.get(peer, ()):
                        if (afd == "1" and a != b and a != p and a in top_set
                                and a in procs and writes_stdout(procs[a].cmd)):
                            pair(a, b)
    return links


def guarded_tree(lock_pid, procs, kids, info=None):
    info = info or {}
    try:
        cmd_pid = int(info.get("cmd_pid") or 0)
    except (TypeError, ValueError):
        cmd_pid = 0
    if "cmd_pid" in info:
        alive = cmd_pid in procs and procs[cmd_pid].ppid == lock_pid
        return [cmd_pid] + descendants(cmd_pid, kids) if alive else []
    return descendants(lock_pid, kids)


def find_jobs(procs, lock_pid=None, own_pid=None, say=None, quick=None, info=None, lsof=None):
    own_pid = os.getpid() if own_pid is None else own_pid
    kids = children_map(procs)
    skip = {own_pid, 1, 0} | set(descendants(own_pid, kids))
    jobs, taken = [], set()

    qpid = int(quick["pid"]) if quick else None
    if qpid in procs and qpid != lock_pid and qpid not in skip:
        qtree = [c for c in descendants(qpid, kids) if c not in skip]
        members = sorted((procs[c] for c in qtree), key=lambda p: -p.age)
        jobs.append(Job(procs[qpid], members, "quick", quick=True, info=quick))
        skip |= {qpid} | set(qtree)

    if lock_pid in procs and lock_pid not in skip:
        members = [procs[c] for c in guarded_tree(lock_pid, procs, kids, info) if c not in skip]
        members.sort(key=lambda p: -p.age)
        kinds_ = [kind(m.cmd) for m in members]
        heavy_ = [x for x in kinds_ if x]
        if heavy_ and all(x == "exempt" for x in heavy_):
            k = "exempt"
        elif any(_kind(m.cmd) == "held" for m in members):
            k = "held"
        else:
            k = "pause"
        jobs.append(Job(procs[lock_pid], members, k, guarded=True, info=info))
        taken = {p.pid for p in members} | {lock_pid}

    kinds = {pid: kind(p.cmd) for pid, p in procs.items() if pid not in skip and pid not in taken}
    heavy = {pid for pid, k in kinds.items() if k}
    tops = []
    for pid in sorted(heavy):
        anc, seen = procs[pid].ppid, set()
        nested = False
        while anc in procs and anc not in seen:
            seen.add(anc)
            if anc in heavy:
                nested = True
                break
            anc = procs[anc].ppid
        if not nested:
            tops.append(pid)

    root = {pid: pid for pid in tops}

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    if len(tops) > 1:
        links = pipe_links(tops, procs, lsof=lsof)
        if links is None:
            links = set()
            if say:
                say(f"lsof failed: {len(tops)} heavy processes kept as separate jobs")
        for a, b in links:
            root[find(a)] = find(b)

    groups = {}
    for pid in tops:
        groups.setdefault(find(pid), []).append(procs[pid])

    for group in groups.values():
        group.sort(key=lambda t: (-t.age, t.pid))
        members = []
        for t in group:
            members += [t] + [procs[c] for c in descendants(t.pid, kids) if c not in skip and c not in taken]
        if any(kinds.get(m.pid) == "held" for m in members):
            k = "held"
        elif all(kinds.get(t.pid) == "exempt" for t in group):
            k = "exempt"
        else:
            k = "pause"
        job = Job(group[0], members, k, tops=group)
        young = k == "pause" and not job.has_stopped and all(
            os.path.basename(t.cmd.split()[0]) == "ffmpeg" and t.age < GRACE for t in group
        )
        if not young:
            jobs.append(job)

    jobs.sort(key=lambda j: (not j.quick, -j.age))
    return jobs


def plan(jobs):
    """Return [(action, job)] where action is 'pause' or 'resume'. Pure function."""
    actions = []
    free = [j for j in jobs if j.quick or j.exempt]
    rest = [j for j in jobs if j not in free]
    quick_on = any(j.quick and not j.overrun for j in free)
    held = [j for j in rest if j.held and j.has_running]
    guarded = [j for j in rest if j.guarded][:1]
    if guarded and held and not guarded[0].has_running:
        guarded = []
    keep = held if quick_on else held + guarded
    if not keep and not quick_on:
        whole = [j for j in rest if not j.has_stopped and j.members]
        part = [j for j in rest if j.has_running]
        paused = [j for j in rest if j.paused]
        keep = (whole or part or paused)[:1]
    for j in rest:
        if j in keep:
            if j.has_stopped:
                actions.append(("resume", j))
        elif j.has_running and not j.held:
            actions.append(("pause", j))
    for j in free:
        if j.has_stopped:
            actions.append(("resume", j))
    return actions


def active_locks(procs):
    info = lock_info(procs, LOCK)
    qinfo = lock_info(procs, QUICK_LOCK)
    return (
        info if info and not info.get("waiting") else None,
        qinfo if qinfo and not qinfo.get("waiting") else None,
    )


def log(msg, path=LOG):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def act(actions, kill=os.kill, say=log, dry_run=False):
    for action, j in actions:
        sig = signal.SIGSTOP if action == "pause" else signal.SIGCONT
        targets = [p for p in j.members if (p.stopped if action == "resume" else not p.stopped)]
        if not dry_run:
            for p in targets:
                try:
                    kill(p.pid, sig)
                except (ProcessLookupError, PermissionError):
                    pass
        tag = " (guarded)" if j.guarded else " (quick)" if j.quick else ""
        prefix = "[dry-run] " if dry_run else ""
        say(
            f"{prefix}paused {j.label()}{tag} (waits its turn)"
            if action == "pause"
            else f"{prefix}resumed {j.label()}{tag}"
        )


def mins(sec):
    sec = max(0, int(sec))
    return f"{sec // 60} min" if sec < 5400 else f"{sec / 3600:.1f} h"


def status_text(procs):
    info, quick = active_locks(procs)
    lock_pid = int(info["pid"]) if info else None
    jobs = find_jobs(procs, lock_pid, quick=quick, info=info)
    run = [j for j in jobs if not j.exempt and (j.has_running or not j.members)]
    paused = [j for j in jobs if not j.exempt and j.members and not j.has_running]
    lines = []

    def row(j):
        what = "quick" if j.quick else "guarded" if j.guarded else j.kind
        extra = ""
        if len(j.tops) > 1:
            extra = f"  (piped with {', '.join(str(t.pid) for t in j.tops[1:])})"
        return f"  {what:8} {j.name()[:40]:40} pid {j.top.pid:<6} {mins(j.age):>7}{extra}"

    if run:
        lines.append("RUNNING")
        lines += [row(j) for j in run]
    if paused:
        lines.append("PAUSED (resume order: guarded first, then oldest)")
        order = [j for j in paused if j.guarded] + [j for j in paused if not j.guarded]
        lines += [row(j) for j in order]
    exempt = [j for j in jobs if j.exempt]
    if exempt:
        lines.append(f"EXEMPT (never paused): {len(exempt)}")
    return "\n".join(lines) if lines else "no heavy jobs"


def status_line(procs):
    info, quick = active_locks(procs)
    lock_pid = int(info["pid"]) if info else None
    jobs = find_jobs(procs, lock_pid, quick=quick, info=info)
    parts = []
    for j in jobs:
        if j.exempt or (j.members and not j.has_running):
            continue
        parts.append(("quick: " if j.quick else "") + j.name()[:28] + f" {mins(j.age)}")
    paused = sum(1 for j in jobs if not j.exempt and j.members and not j.has_running)
    if paused:
        parts.append(f"{paused} paused")
    return "render: " + " · ".join(parts) if parts else ""


def write_status(procs, path=STATUS, now=None):
    now = time.time() if now is None else now
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    try:
        tmp.write_text(json.dumps({"t": now, "line": status_line(procs)}), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except OSError:
        pass


def tick(say=log, dry_run=False):
    TICK_LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(str(TICK_LOCK), "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        procs = snapshot()
        info, quick = active_locks(procs)
        lock_pid = int(info["pid"]) if info else None
        actions = plan(find_jobs(procs, lock_pid, say=say, quick=quick, info=info))
        act(actions, say=say, dry_run=dry_run)
        if not dry_run:
            write_status(snapshot())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--status" in argv:
        print(status_text(snapshot()))
        return 0
    if "--line" in argv:
        print(status_line(snapshot()))
        return 0
    if "--dry-run" in argv:
        tick(say=print, dry_run=True)
        return 0
    tick()
    return 0


if __name__ == "__main__":
    sys.exit(main())
