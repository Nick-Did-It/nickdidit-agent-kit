# One render at a time (macOS render queue)

By Nick (nickdidit).

When multiple coding agents run on a 16 GB Apple Silicon Mac, two or three background Blender renders and `ffmpeg` encodes can launch at once, push swap past capacity, and panic the machine. Killing jobs wastes hours of progress; blocking every short preview behind a 900-frame render stalls the workflow.

This pattern keeps **one heavy compute job active at a time** using `SIGSTOP` and `SIGCONT`, lets short jobs finish untouched, and groups piped processes so nothing deadlocks. The standalone implementation lives in [tools/render-queue/render_queue.py](../tools/render-queue/render_queue.py).

## 1. Two job classes: pausable vs held

- **Pausable (`SIGSTOP` / `SIGCONT`):** background Blender (`blender -b` / `--background`), `ffmpeg` past a 3-minute grace period, and `demucs`. While another heavy job holds the slot, newer pausable jobs are stopped (`ps` stat `T`) and resumed oldest-first when the slot clears. The 3-minute `ffmpeg` grace period lets thumbnails, probes, and short muxes finish without waiting.
- **Held (never paused):** browser and script renders (`render*.py`, `render*.mjs`/`js`, `remotion render`, `hyperframes render`). They occupy the heavy slot so pausable jobs wait behind them, but are never sent `SIGSTOP` because Playwright timeouts and Chromium's GPU watchdog can kill a suspended browser render.
- **Exempt:** test clips matching a temp-folder substring (`RENDER_QUEUE_EXEMPT`) and interactive GUI apps (Blender with a window, browsers, DAWs).

## 2. Group process trees and real pipes

A single job is the topmost heavy process plus every descendant under it, so a render script's own `ffmpeg` pipe or headless browser always moves with it.

Two top-level heavy processes joined by a pipe (`ffmpeg ... | ffmpeg ...`, or a script relaying frames between a decoder `ffmpeg` and an encoder `ffmpeg`) must also be treated as **one job**. Pausing the feeder while the encoder holds the slot deadlocks both processes forever. When 2+ top-level heavy processes exist, the queue runs `lsof -nPw -F pfdtn` on just those PIDs (roughly 20 ms on macOS) and merges any processes sharing a real pipe peer address. Parallel processes launched from the same shell without a pipe (`a & b & wait`, `xargs -P`) remain separate jobs and take turns.

## 3. Optional quick lane (short previews without waiting an hour)

A 7-frame test still should not wait 40 minutes behind a full animation render. A wrapper can claim an optional `quick-job.lock` (under `$RENDER_QUEUE_DIR`, default `~/.render-queue`) with a short cap (for example, 5 minutes):

- While the quick job is within its cap, the queue pauses any running pausable render (held renders stay running) and resumes it as soon as the quick job exits.
- Because a paused Blender process still holds its RAM, only start a quick job beside a big render when macOS memory pressure is normal (`sysctl -n kern.memorystatus_vm_pressure_level` equals `1`).
- Past the cap (plus a small slack window), the queue treats the quick job as overrun and resumes the big render alongside it rather than killing anything.

## 4. Rules for coding agents

- **Never kill or manually `kill -CONT` a `T` (stopped) render.** Check `python3 tools/render-queue/render_queue.py --status` first: a stopped process is waiting its turn, not hung.
- **Check memory pressure before starting long jobs.** Do not launch a multi-hour render when `kern.memorystatus_vm_pressure_level` is already above `1` with nothing running.
- **Write frames to disk and skip finished frames.** Checkpointing makes restarts cheap if the machine reboots or a job fails mid-sequence.
- **Pair with [overnight-render](../skills/overnight-render/SKILL.md)** (`caffeinate -dimsu`) when leaving long renders running unattended.
