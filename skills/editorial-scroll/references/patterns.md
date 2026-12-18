# Editorial scroll CSS, JS, and Playwright patterns

Reference CSS, JS, and Playwright recipes for editorial scroll layouts. Swap color and font custom properties to match the target brand.

## 1. Scroll progress hairline on sticky header

```css
.site-header {
  position: sticky;
  top: 0;
  z-index: 40;
}

@supports (animation-timeline: scroll(root)) {
  .site-header::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: -1px;
    height: 2px;
    background-color: var(--accent);
    transform-origin: left center;
    transform: scaleX(0);
    animation: scroll-progress linear both;
    animation-timeline: scroll(root);
    pointer-events: none;
  }
}

@keyframes scroll-progress {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}
```

## 2. GPU scroll-linked media settle and hairline draw

Use `overflow: clip` on every image wrapper that contains a `view()` animated child. `overflow: hidden` establishes a scroll container per CSS spec and prevents `view()` from tracking page scroll.

```css
.editorial-media,
.hero-split-media {
  overflow: clip;
}

.rule-draw {
  position: relative;
}

.rule-draw::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background-color: var(--rule);
}

@supports (animation-timeline: view()) {
  .editorial-media img {
    transform: scale(1.07);
    transform-origin: center center;
    animation: media-settle linear both;
    animation-timeline: view();
    animation-range: entry 0% cover 42%;
  }

  .editorial-media-hero img {
    transform: scale(1.06);
    animation: hero-media-settle linear both;
    animation-timeline: view();
    animation-range: cover 0% exit 100%;
  }

  .rule-draw::before {
    transform-origin: left center;
    animation: hairline-draw linear both;
    animation-timeline: view();
    animation-range: entry 0% entry 65%;
  }
}

@keyframes media-settle {
  from { transform: scale(1.07); }
  to { transform: scale(1); }
}

@keyframes hero-media-settle {
  from { transform: scale(1.06); }
  to { transform: scale(1); }
}

@keyframes hairline-draw {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}
```

## 3. Progressive reveal with immediate keyboard focus visibility

Mark only below-the-fold `[data-reveal]` elements in JS so pages without JS or elements already above the fold never start hidden. Reveal immediately at `0ms` on `:focus-within`.

```css
.reveal-pending {
  opacity: 0;
  transform: translateY(16px);
  transition: opacity 560ms var(--ease-out), transform 560ms var(--ease-out);
}

.reveal-pending.is-visible {
  opacity: 1;
  transform: translateY(0);
}

.reveal-pending:focus-within {
  opacity: 1;
  transform: translateY(0);
  transition-duration: 0ms;
}

@media (prefers-reduced-motion: reduce) {
  .site-header::after {
    display: none;
  }

  .editorial-media img,
  .editorial-media-hero img,
  .rule-draw::before {
    animation: none !important;
    transform: none !important;
  }

  .reveal-pending,
  .reveal-pending.is-visible {
    opacity: 1 !important;
    transform: none !important;
    transition: none !important;
  }
}
```

```js
(function initScrollReveals() {
  var items = Array.prototype.slice.call(document.querySelectorAll("[data-reveal]"));
  if (!items.length) return;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!("IntersectionObserver" in window)) return;

  var vh = window.innerHeight || 800;
  var pending = [];
  items.forEach(function (el) {
    if (el.getBoundingClientRect().top >= vh) {
      el.classList.add("reveal-pending");
      pending.push(el);
    }
  });
  if (!pending.length) return;

  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-visible");
        observer.unobserve(entry.target);
      }
    });
  }, { rootMargin: "0px 0px -6% 0px", threshold: 0.05 });

  pending.forEach(function (el) { observer.observe(el); });
})();
```

## 4. Sticky spreads, composed pull-quotes, and single-row mobile pills

```css
/* Sticky left chapter heading beside scrolling hairline rows */
.chapter-grid {
  display: grid;
  grid-template-columns: minmax(240px, 0.36fr) minmax(0, 0.64fr);
  gap: clamp(32px, 5vw, 72px);
  align-items: start;
}

.chapter-sticky {
  position: sticky;
  top: 108px;
}

/* Asymmetric events or work list paired with sticky vertical-hairline spotlight */
.events-voices-spread {
  display: grid;
  grid-template-columns: minmax(0, 1.24fr) minmax(0, 0.86fr);
  gap: clamp(36px, 5vw, 72px);
  align-items: start;
}

.events-quote-rail {
  position: sticky;
  top: 108px;
  align-self: start;
  padding-left: clamp(28px, 4vw, 52px);
  border-left: 1px solid var(--rule-strong);
}

/* Composed editorial lead quote scale */
.editorial-quote-lead blockquote {
  font-size: clamp(1.18rem, 1.55vw, 1.44rem);
  line-height: 1.56;
  max-width: 56ch;
}

/* Mobile collapse and single-row segmented pills */
@media (max-width: 880px) {
  .chapter-grid,
  .events-voices-spread {
    grid-template-columns: 1fr;
  }

  .chapter-sticky,
  .events-quote-rail {
    position: static;
  }

  .events-quote-rail {
    padding-left: 0;
    padding-top: 32px;
    border-left: 0;
    border-top: 1px solid var(--rule-strong);
  }
}

/* Invisible-border row action with gliding arrow (replaces stacked pill buttons) */
.action-link {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 44px;
  padding: 6px 0;
  font-family: var(--font-ui);
  font-weight: 600;
  color: var(--ink-accent);
  text-decoration: none;
  background: linear-gradient(currentColor, currentColor) left calc(100% - 7px) / 100% 1px no-repeat;
  white-space: nowrap;
}

.action-link::after {
  content: "\2192";
  display: inline-block;
  font-weight: 400;
  transition: transform 260ms var(--ease-out);
}

@media (hover: hover) and (pointer: fine) {
  .action-link:hover::after {
    transform: translateX(4px);
  }
}

/* Borderless baseline filter tabs (stay single-row cleanly at 390px) */
.filter-bar {
  display: inline-flex;
  flex-wrap: nowrap;
  border-bottom: 1px solid var(--rule);
  gap: 24px;
  margin-bottom: 36px;
}

.filter-btn {
  min-height: 44px;
  background: transparent;
  border: 0;
  padding: 10px 2px;
  margin-bottom: -1px;
  color: var(--ink-muted);
  cursor: pointer;
  white-space: nowrap;
  box-shadow: inset 0 -2px 0 transparent;
}

.filter-btn[aria-pressed="true"] {
  color: var(--ink);
  font-weight: 600;
  box-shadow: inset 0 -2px 0 var(--ink-accent);
}

@media (max-width: 520px) {
  .filter-bar {
    max-width: 100%;
    gap: 18px;
  }

  .filter-btn {
    padding: 10px 0;
    font-size: 0.92rem;
  }
}

@media (forced-colors: active) {
  .action-link {
    text-decoration: underline;
    text-underline-offset: 0.25em;
  }

  .filter-btn[aria-pressed="true"] {
    border-bottom: 2px solid Highlight;
  }
}
```

## 5. Playwright verification assertions

Always close the browser instance in a `finally` block so leftover headless Chromes never interfere with desktop Chrome automation.

```js
// 1. Zero horizontal overflow at 1440px and 390px
const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
if (overflow) throw new Error("Horizontal overflow detected");

// 2. Zero-delay :focus-within visibility on a below-the-fold reveal target's own block
// Runs at y = 0 before scrolling so IntersectionObserver has not yet added .is-visible.
const focusLink = page.locator(".reveal-pending:not(.is-visible) a").first();
const op = await focusLink.evaluate((el) => {
  el.focus({ preventScroll: true });
  return getComputedStyle(el.closest(".reveal-pending")).opacity;
});
if (parseFloat(op) < 0.99) throw new Error("Focus target stayed transparent: " + op);

// 3. Live scroll-linked view() transform delta (proves overflow: clip is not trapped)
const t0 = await page.evaluate(() => getComputedStyle(document.querySelector(".hero-split-media img")).transform);
await page.evaluate(() => window.scrollTo(0, 500));
await page.waitForTimeout(150);
const t500 = await page.evaluate(() => getComputedStyle(document.querySelector(".hero-split-media img")).transform);
if (t0 === t500) throw new Error("view() media settle did not change on scroll");

// 4. Single-row filter pills at 390px
const tops = await page.evaluate(() =>
  Array.from(document.querySelectorAll(".filter-btn")).map((b) => Math.round(b.getBoundingClientRect().top))
);
if (tops.length && new Set(tops).size > 1) throw new Error("Filter bar wrapped at 390px");

// 5. Lazy images decode cleanly when scrolled into view
for (const img of await page.locator("img").all()) {
  await img.scrollIntoViewIfNeeded();
  const handle = await img.elementHandle();
  await page.waitForFunction((el) => el.complete && el.naturalWidth > 0, handle, { timeout: 10000 });
}
```
