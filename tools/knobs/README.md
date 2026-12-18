# knobs.js

A 45-line, zero-dependency slider panel for tuning live web animations, shaders, and game prototypes, then pasting exact numeric deltas back to a coding agent.

## Usage

Copy `knobs.js` next to your HTML page and wrap the constants you want to tune:

```html
<script src="knobs.js"></script>
<script>
  const k = Knobs(
    { speed: [1, 0, 3], glow: '#ff8800', trails: true, v1: false },
    () => redraw()
  );
</script>
```

Read `k.speed`, `k.glow`, and `k.trails` anywhere in your code. Numeric knobs take `[start, min, max, step?]`.

- Press backtick (`` ` ``) or tap the bottom-right button to open the panel.
- Values persist in `localStorage` per pathname.
- Click **Copy changes** to copy lines like `speed: 1 -> 1.4` straight into your agent prompt.
- On a production hostname without `?knobs`, `Knobs()` returns the starting values and mounts nothing.

## Lookdev tips

- Add a `v1: false` boolean knob plus a `B` keydown handler to flip between baseline and new work for instant before/after checks.
- Read a `?shot=N` query param on the page so you can jump straight to the scene or frame under review.
