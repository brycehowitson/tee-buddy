# Tee-Buddy Design System (`DESIGN.md`)

## Visual World
**Early-2000s Downtown LA Apparel Studio** — inspired by 2003–2008 American Apparel wholesale blank catalogs, garment spec sheets, and daylight cyclorama lookbooks.

* **Mode:** Operate (a fast, legible print-production studio tool where fashion craft lives in typography, proportion, garment color, and restraint).
* **Refused Defaults:** No dark-mode AI SaaS cards, no indigo/purple gradients, no rounded pill soup, no glassmorphism, no eyebrow kickers, no numbered section headers (`01 / 02 / 03`), and no developer debug badges in the masthead.

---

## Color Tokens (`frontend/src/style.css`)

| Role | Token | Value | Usage |
| :--- | :--- | :--- | :--- |
| Primary Ground | `--paper` | `#ffffff` | Masthead, spec inspector, controls |
| Studio Cyclorama | `--cyclorama` | `#ecebe7` | Daylight garment preview stage |
| Subtle Surface | `--surface-tint` | `#f6f5f2` | Hover cells, input focus, garment ground chip |
| Primary Ink | `--ink` | `#0a0a0a` | Type, active invert fills, primary CTAs, strong rules |
| Secondary Ink | `--ink-secondary` | `#4a4945` | Sub-copy, spec metadata |
| Muted Ink | `--ink-muted` | `#6e6c66` | Hints, secondary readouts |
| Hairline Rule | `--rule` | `#d6d4ce` | Section dividers |
| Strong Rule | `--rule-strong` | `#0a0a0a` | Architectural grid borders, inputs, segmented bars |
| Signal Accent | `--signal` | `#c81e1e` | Word-count warning / craft accent (sparingly) |
| Approved State | `--ok-bg` / `--ok-border` / `--ok-ink` | `#eef7f0` / `#1b6b3a` / `#114726` | Pre-flight approved banner |
| Blocked State | `--warn-bg` / `--warn-border` / `--warn-ink` | `#fdf6e7` / `#9a5b00` / `#6b3f00` | Pre-flight revision banner |
| Error State | `--err-bg` / `--err-border` / `--err-ink` | `#fdf0ef` / `#b91c1c` / `#881313` | API / network error banner |

### Garment Color Wall (`backend/tee_agent/templates.py`)
12 flat, sharp-edged (`0px` radius) garment swatches modeled on classic blank jersey palettes:
`White`, `Natural`, `Heather Grey`, `Asphalt`, `Black`, `Navy`, `Lapis`, `Forest`, `Kelly Green`, `Cranberry`, `Sunshine`, `Truffle` + a `Custom` color picker.

---

## Typography
* **Single Neo-Grotesk Family:** `'Archivo', 'Helvetica Neue', Helvetica, Arial, sans-serif` (loaded via Google Fonts in `frontend/index.html`, weights `400–800`).
* **Wordmark:** `20px`, weight `800`, tracking `-0.04em`, uppercase (`TEE BUDDY`).
* **Section Headings:** `13px`, weight `800`, tracking `+0.06em`, uppercase.
* **UI Controls & Buttons:** `11px–12px`, weight `700`, tracking `+0.05em–0.06em`, uppercase.
* **Numerals:** `font-variant-numeric: tabular-nums` (`.tabular`) on all dimensions, zoom readouts, slider values, word counts, and validation scores.

---

## Layout & Signature Moves
1. **Four-Step Studio Workflow (`App.vue`):**
   * **Masthead Stepper:** Sharp `1px` segmented toggle (`1. Brief` / `2. Preview` / `3. Refine` / `4. Export`).
   * **Step 1 — Brief (`360px` / `1fr`):** Compact sticky garment preview (`ShirtCanvas.vue`) + Garment Color Wall (`ColorWall.vue`) on the left, paired with the Print Style matrix (`TemplateSelector.vue`) and 1–3 spot-ink Artwork Brief form (`DesignControls.vue`, drafting fast at `1K` with no upfront resolution clutter) on the right.
   * **Step 2 — Preview (`1fr` / `360px`):** Full-height daylight garment stage (`ShirtCanvas.vue`) with `1×` / `1.75×` / `2.5×` zoom on the left, paired with `PreviewPanel.vue` for colorway inspection, spot-ink proof swatches, and `Separate Ink Layers & Refine` trigger.
   * **Step 3 — Refine (`1fr` / `380px`):** Multi-layer `ShirtCanvas.vue` stage paired with `RefinementPanel.vue` for per-ink `Show`/`Hide` toggles, Nano Banana 3 exact-HEX ink recoloring, colorway swaps, placement sliders, ink blend/wrinkle finish, and **`Continue to Export & Upscale`**.
   * **Step 4 — Export (`1fr` / `400px`):** Finalized composite garment preview + checkerboard Separation Plates & Solid-Black Film Positives proof grid on the left, paired with `ExportPanel.vue` for Nano Banana 3 `2K`/`4K` upscaling, 4-corner registration marks, print-shop spec ticket (`README-PRINT-SPEC.txt`), individual PNG downloads, and full ZIP export.
   * Collapses cleanly to a single column below `960px`.
2. **High-Contrast Black/White Invert Selection:** Every active state (print style cell, segmented ink/resolution toggle, zoom preset, active button hover) snaps cleanly to `#0a0a0a` ground with `#ffffff` ink at `0px` border-radius (`150ms cubic-bezier(0.22, 1, 0.36, 1)`).
3. **Daylight Loading Feedback:** Top `3px` sweeping black hairline progress bar + crisp bottom status tag—no dark blurred spinner overlay.
