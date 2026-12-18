# render-queue

Standalone macOS queue manager that keeps one heavy local render (`blender -b`, `ffmpeg`, `demucs`, or browser/script renders) running at a time so multiple coding agents do not thrash memory or crash a 16 GB Mac. Uses Python 3.9+ standard library only.

See [docs/one-render-at-a-time.md](../../docs/one-render-at-a-time.md) for the full architecture and design rationale.

## Commands

```bash
python3 tools/render-queue/render_queue.py --status    # show running and paused jobs
python3 tools/render-queue/render_queue.py --line      # compact status-bar string
python3 tools/render-queue/render_queue.py --dry-run   # print pause/resume plan without signaling
python3 tools/render-queue/render_queue.py             # enforce one pass (SIGSTOP/SIGCONT)
```

## Configuration

- `RENDER_QUEUE_DIR`: state directory for `render-queue.log`, `status.json`, `tick.lock`, and optional wrapper locks (default: `~/.render-queue`).
- `RENDER_QUEUE_GRACE`: seconds an `ffmpeg` process may run before the queue manages it (default: `180`, so thumbnails and quick probes finish untouched).
- `RENDER_QUEUE_EXEMPT`: comma-separated command substrings that are never paused (default: `render-queue-test-`).

## Optional launchd schedule (every 15 seconds)

Save a plist at `~/Library/LaunchAgents/local.render-queue.plist` pointing at your clone's `render_queue.py` with `StartInterval` set to `15`, then load it with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.render-queue.plist`.

## Tests

```bash
python3 -m unittest discover -s tools/render-queue
```
