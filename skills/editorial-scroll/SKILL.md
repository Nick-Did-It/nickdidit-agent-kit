---
name: editorial-scroll
description: "Build or redesign marketing, client, or portfolio sites with a no-box editorial scroll layout: alternating full-bleed color bands, 1px hairlines, sticky spreads, GPU scroll photography, and Playwright checks."
metadata:
  author: Nick
---

# Editorial scroll

By Nick (nickdidit).

Build websites that read like a print magazine in motion: full-bleed alternating color bands, crisp 1px hairlines, varied spread geometry, and GPU-driven scroll settle, with zero white card boxes.

Read [references/patterns.md](references/patterns.md) when implementing CSS, JS, or Playwright checks.

## Scope

- Apply to marketing sites, portfolios, landing pages, studio sites, and scroll-feel redesigns.
- Keep the target brand's verified palette, typography, photography, and copy. Replace CSS custom property values with the target brand's tokens.

## 1. Set the band cadence

Define three harmonious full-bleed surface tokens from the target brand: deep dark anchor, primary light ground, and soft tonal tint.

- Alternate full-bleed section surfaces down the entire page so no two adjacent bands share a background color. Target rhythm for a full homepage: dark hero, light chapter, tonal spread, dark feature band, light callout band, tonal closing spread, dark footer.
- Separate rows and columns with 1px horizontal or vertical hairline rules instead of bordered cards, drop shadows, or rounded boxes.

Completion check: every section on the page has a distinct surface from the sections directly above and below it, and zero content items sit inside boxed cards.

## 2. Vary spread geometry across the scroll

Give each band a distinct layout proportion so scrolling feels paced rather than stacked.

- **Hero:** Full-bleed split with dark typography on one half and an edge-to-edge photograph or video on the other.
- **Sticky chapter spread:** Pin the section heading, brief intro, and index link in a narrow left column while 1px hairline-ruled rows scroll past on the right.
- **Asymmetric content plus editorial spotlight:** Pair a primary list such as upcoming events, projects, or services on the left with a sticky right rail separated by a single 1px vertical rule holding a client quote, studio note, or live proof point.
- **High-contrast voice band:** Set secondary quotes or principles directly on the deep dark band in a two-column vertical-hairline spread. Keep lead pull-quotes composed at `clamp(1.18rem, 1.55vw, 1.44rem)` with `1.56` line-height and `max-width: 56ch` so multi-sentence text stays readable on desktop.
- **Horizontal callout band:** Use a 2px dark top rule over a two-column light spread for newsletter signups or primary CTAs.
- **Closing visual bookend:** Mirror the hero photograph side at the bottom of the page with an unboxed portrait or studio plate opposite credentials or an about summary.
- **No pill blocks on rows or filters:** Use invisible-border underlined `.action-link` controls with a gliding trailing arrow (`→`) for repeating offering, project, or event rows and secondary links, so phone screens never stack heavy button blobs. Render filter bars and active nav states as borderless baseline tabs with a 2px bottom indicator hairline. Reserve sharp `2px` hairline frames for one primary focal action per band.
- **Typography:** Prefer self-hosted literary serif reading prose (such as `EB Garamond` with `oldstyle-nums` and a UI face with `lining-nums tabular-nums` for dates and prices) when it fits the brand, with italic sentence-case eyebrows instead of tracked uppercase labels.

Completion check: no two consecutive bands share the same column layout, desktop pages use sticky left or right rails where vertical lists exceed one viewport height, and repeating rows use borderless arrow actions instead of stacked pill buttons.

## 3. Add GPU scroll motion with keyboard and reduced-motion safety

Consult [references/patterns.md](references/patterns.md) for the exact CSS and JS rules.

- **Scroll progress hairline:** Render a thin 2px accent hairline along the sticky header bottom using `animation-timeline: scroll(root)` under `@supports`, scaling cleanly on the compositor via `transform: scaleX(...)`.
- **Media settle and hairline draw:** Animate photo `transform: scale(...)` and rule `transform: scaleX(...)` with `animation-timeline: view()`. Always set `overflow: clip` on media wrappers instead of `overflow: hidden`, because `overflow: hidden` creates a scroll container that traps `view()` and freezes the animation.
- **Progressive reveals:** Only mark elements starting below the initial viewport with `.reveal-pending` in JS, reveal via `IntersectionObserver`, and add `.reveal-pending:focus-within { opacity: 1; transform: translateY(0); transition-duration: 0ms; }` so keyboard Tab focus never lands on a transparent target.
- **Reduced motion:** Disable scroll-linked animations, transitions, and progress bars under `@media (prefers-reduced-motion: reduce)` and leave all content immediately visible.
- **Single-row mobile controls:** Keep segmented filter pills and compact nav controls on one row at 390px using `white-space: nowrap`, tighter mobile horizontal padding, and a non-oval fallback radius.

Completion check: every motion effect animates only `transform` or `opacity`, every `view()` wrapper uses `overflow: clip`, and keyboard focus plus reduced motion work immediately.

## 4. Verify live in Playwright before review

Never rely on macOS headless Chrome CLI for 390px mobile checks because macOS clamps Chrome windows near 500px. Run Playwright at 1440x900 desktop and 390x844 mobile against the built output and verify all six gates:

1. `document.documentElement.scrollWidth <= window.innerWidth` on every route at 1440px and 390px.
2. Live scroll-linked `view()` transform delta: computed `transform` on a hero or editorial image changes between `y = 0` and `y = 500`.
3. Immediate keyboard visibility: focusing a link inside a below-the-fold `.reveal-pending` block yields `opacity: 1` at `0ms`.
4. Single-row mobile pills: all buttons inside `.filter-bar` share the same `getBoundingClientRect().top` at 390px.
5. Loaded photography: scroll each lazy image into view and wait for `complete && naturalWidth > 0`.
6. Visual inspection: capture and read desktop and mobile PNGs to catch spacing, contrast, or cropping flaws before handoff or review.

Completion check: all six Playwright gates pass and screenshots have been visually inspected.
