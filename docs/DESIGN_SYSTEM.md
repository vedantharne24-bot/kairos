# Design system — "Ink & Signal"

Kairos should feel like an **academic instrument**, not an ERP screen: precise, calm, honest about uncertainty, with
one bright signal pointing at what matters. Tokens live in [`frontend/src/styles/index.css`](../frontend/src/styles/index.css).

## Concept

* **Ink** — the surface: warm graphite in dark mode, exam-paper cream in light mode, overlaid with a faint **graph-paper grid**.
* **Signal** — a highlighter lime used sparingly for the single most important element (primary action, the prediction needle,
  positive contributions, the active nav item). In light mode the highlighter fill and a deeper olive "signal line" for text/strokes are separate tokens so contrast stays accessible.
* **Instrument motifs** — dials with tick marks, reference ticks (pass mark, target), registration-mark corners on featured cards,
  mono index labels ("01 — Your current trajectory"), and highlighter swipes behind key words.

## Colour tokens

| Token | Light ("Paper") | Dark ("Ink") | Use |
|---|---|---|---|
| `bg` | `#F2F0E9` | `#0A0C0B` | Page canvas |
| `surface` / `surface-2` / `surface-3` | `#FFFEFB` / `#F6F4EE` / `#ECEAE2` | `#121714` / `#171D19` / `#1E2620` | Cards, wells, tracks |
| `line` / `line-strong` | ink @ 9% / 18% | paper @ 8% / 16% | Hairlines, borders |
| `ink` / `muted` / `faint` | `#141612` / `#575E51` / `#858B7F` | `#EAEEE3` / `#A3AB9B` / `#6C7463` | Text hierarchy |
| `signal` | `#CDF03A` | `#D4FF3A` | Primary fill, highlighter |
| `signal-line` | `#4F6B00` | `#D4FF3A` | Accent text, strokes, low risk |
| `amber` | `#B06800` | `#FFB547` | Medium risk, warnings |
| `ember` | `#D4442A` | `#FF6B4A` | High risk, negative contributions, pass-mark reference |
| `ice` | `#19709F` | `#8CD4FF` | Information, target reference, secondary series |

Risk is never conveyed by colour alone: pills carry the word, charts carry labels or text equivalents.

## Typography

| Role | Typeface | Notes |
|---|---|---|
| Display | **Instrument Serif** (regular + italic) | Page titles and big statements; italics for emphasis ("What the model *sees*.") |
| UI | **Geist** (variable) | Body, controls, card titles |
| Data | **JetBrains Mono** (variable) | Numbers (tabular, slashed zero), eyebrows in uppercase with 0.16em tracking |

Scale: 11 (eyebrow) · 12–13 (meta) · 14–15 (body) · 17 (card title) · 26–30 (subject display) · 40–56 (page title) · 64–84 (hero).

## Shape, depth, spacing

* Radii: fields 12px · cards 22px · panels/dialogs 28px · pills full.
* Depth: light mode uses soft two-layer shadows; dark mode uses an inner top highlight plus a deep ambient shadow (no flat black cards).
* Glass is reserved for sticky bars and overlays (`backdrop-blur`), never for content cards.
* Spacing on a 4px grid; cards use 20–24px padding; page gutters 16/24/40px by breakpoint.

## Components

Buttons (primary signal fill with glow, secondary outlined, ghost, danger, ink) · Card + CardHeader (index, eyebrow, title, action) ·
RiskPill · Delta (arrow + true minus sign) · Tag · Field/Select/Slider/Switch/Segmented/ChipGroup · Modal and Sheet (focus-trapped) ·
Skeleton, EmptyState, ErrorState · ProgressRing/Bar · AnimatedNumber · Toasts.

## Data visualisation

Every chart answers one question:

| Chart | Question |
|---|---|
| ScoreGauge | Where am I, how uncertain is it, and how far from passing and from my target? |
| Waterfall | Which inputs moved my prediction up or down, and by how many marks? |
| SubjectBars | Which subjects are weakest, with uncertainty, relative to pass mark and target? |
| TrendChart | Is my trajectory improving? |
| What-if panel | What would change if I studied more / attended more? |
| RiskBar | How is risk distributed in this group? |
| Class trend (faculty) | Is the class improving, and is the high-risk group shrinking? |
| Attendance scatter (faculty) | Where do students sit relative to the 75% line and the pass mark? |
| Calibration / partial dependence (model card) | Are probabilities honest? How does the model respond to each input? |

Series colours come from the same tokens (resolved at runtime by `useChartColors`), axes use mono 10–11px labels, grids are hairlines.

## Motion principles

* **Purposeful:** reveal on scroll (once), count-up numbers, gauge arcs drawn on load, waterfall bars staggered by factor order,
  layout animation for lists, spring dialogs, toast stacks, page transitions (≤ 300 ms).
* **Fast:** 150–600 ms with an expo-out curve; no bouncing loops in the app UI.
* **Respectful:** `prefers-reduced-motion` disables animation globally and swaps the 3D hero for the static SVG diagram.

## 3D

Used once, where it explains something: the landing "prediction engine" shows academic inputs streaming into the model core and
out as score, risk and actions. It is lazy-loaded, only on desktop-class devices with WebGL, pauses when off-screen, and its labels
are DOM elements projected from 3D positions (crisp text, no extra React roots). Everyone else gets the same diagram as SVG.

## Voice

Plain, warm, specific, and honest about uncertainty: "on track for about 63/100 (likely between 54 and 72)", "the model estimates
roughly +3.6 marks — an estimate, not a guarantee", "Topic revision isn't part of the model, so there's no mark estimate".
