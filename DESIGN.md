# Perf Coach — Design Reference

## Gradient Design System (Home, Weight — current standard)

The home page and weight page use a gradient design language. New pages should follow this system.

### Gradient Background Tokens

| Token | Value | Usage |
|-------|-------|-------|
| `--bg-1` | `#5a8dee` | Gradient start (top-left, light blue) |
| `--bg-2` | `#1f3b8a` | Gradient end (bottom-right, deep navy) |
| `--shell-1` | `#eaf0fb` | Nav bar top |
| `--shell-2` | `#d8e3f5` | Nav bar bottom |
| `--page-bg` | `radial-gradient(ellipse at top left, var(--bg-1) 0%, var(--bg-2) 70%)` | Full-page gradient background |

### Card Tokens

| Token | Value | Usage |
|-------|-------|-------|
| `--card-bg` | `#ffffff` | Floating card surface |
| `--card-border` | `rgba(13, 30, 67, 0.06)` | Subtle card border |
| `--card-radius` | `14px` | Card border-radius |
| `--card-shadow` | `0 2px 12px rgba(13,30,67,0.10), 0 1px 3px rgba(13,30,67,0.06)` | Soft card drop shadow |

### Text Tokens

| Token | Value | Usage |
|-------|-------|-------|
| `--text-primary` | `#0b1530` | Body text on white cards |
| `--text-secondary` | `#5c6886` | Secondary / muted text |
| `--text-tertiary` | `#69748c` | Labels, micro-text (AA 4.77:1; #8b95ad failed) |

### Typography

- **Body / labels**: `Inter Tight` (Google Fonts) — `font-weight` 400/500/600/700
- **Numeric values** (weights, scores, metrics): `JetBrains Mono` (Google Fonts) — `font-weight` 500/600
- **Letter-spacing**: `-0.01em` (body), `-0.025em` (hero headings), `-0.04em` (large numerics)
- Load via: `https://fonts.googleapis.com/css2?family=Inter+Tight:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap`

### Semantic Color Tokens

| Token | Value | Usage |
|-------|-------|-------|
| `--green` | `#2d5e10` | Positive delta text |
| `--green-soft` | `#dff5d6` | Green pill background |
| `--red` | `#7a1a1a` | Negative delta text |
| `--red-soft` | `#ffd9d9` | Red pill background |
| `--amber` | `#6b4408` | Warning text |
| `--amber-soft` | `#fff0c4` | Amber pill background |
| `--accent` | `#e4ff52` | Lime accent (CTA on dark) |

---

## Tokens (#2376) — `frontend/css/tokens.css` is the one token file

Every colour is named by its job there; `v2-components.html` shows all of them.
`scripts/check_design_tokens.py` (CI contract suite) fails when a changed v2/v3/m file
adds a hex colour or font size outside the tokens. Existing cases live in
`scripts/design_tokens_allowlist.txt`, which may only get shorter.

- **Text scale:** 12 (labels, captions) · 14 (body, tables) · 16 (card headings, fields) · 20 / 26 (tile numbers) · 34 (hero). Nothing under 12 px, SVG text included.
- **Colours:** text, muted text, line, surface, good, watch, bad, info, session types, chart series; red/amber on navy use `--c-bad-on-navy` / `--c-watch-on-navy`.
- **Spacing:** 4, 8, 12, 16, 24, 32. **Corners:** card 14, control 10, small 6, pill.

## Keyboard, focus and names (#2379)

One helper, `frontend/js/lib/a11y.js` (loaded on every v2 page), owns all of this. Do not hand-roll focus code.

- **Dialogs, drawers, popovers:** `A11y.open(el, {trigger, onClose, canClose, initialFocus, modal})` moves focus in, keeps Tab inside, makes the page behind `inert`, and `A11y.close(el)` returns focus. Escape closes only the top one; `canClose` lets a confirm or menu above take the key first. `A11y.watch(host)` does the same for a host whose content is swapped by several code paths (Season drawer).
- **Names:** every button, link, field and focusable chart group has a name. Icon-only SVG is `aria-hidden`. A chart group with no action is not a tab stop.
- **Headings:** one H1, an H2 per card (card labels get `role=heading aria-level=2`), `role="main"` on the page shell and a *Skip to content* link.
- **Targets:** 24 px with a mouse, 44 px on touch (`pointer: coarse`). Grow the click area with the `::before` overlay, never the text.
- **Messages:** `A11y.announce(text, {assertive})`. Toasts are `role=status`; a message that says failed/error is also sent to the alert region.
- Hover content must also work by click and keyboard (help marks are focusable buttons).

## Color Tokens (legacy — used by pages still on styles.css; remove when none is left)

**Implemented as CSS custom properties in `frontend/css/styles.css` `:root`.**
Page `<style>` blocks must reference these via `var(--token)`; do not invent
new palette values in pages.

| Token | Value | Usage |
|-------|-------|-------|
| `--primary` | `#3b82f6` | Primary actions, active/selected states, focus borders |
| `--primary-dark` | `#2563eb` | Hover on primary |
| `--focus-ring` | `rgba(59,130,246,0.18)` | Focus box-shadow on inputs/controls |
| `--success` | `#16a34a` | Positive trends, done states |
| `--warning` | `#d97706` | Amber warnings, moderate load |
| `--danger` | `#dc2626` | Errors, destructive actions, high load |
| `--danger-dark` | `#b91c1c` | Hover on danger |
| `--danger-soft` | `#fee2e2` | Delete-button hover background |
| `--text` | `#111827` | Body text |
| `--text-sub` | `#6b7280` | Secondary / muted text (min AA on white) |
| `--border` | `#e5e7eb` | Dividers, card borders |
| `--border-input` | `#d1d5db` | Form-control borders |
| `--surface` | `#ffffff` | Card / panel background |
| `--surface-2` | `#f9fafb` | Page background, alternate rows |
| `--readiness-high` | `#16a34a` | Readiness ≥ 70 |
| `--readiness-mid` | `#d97706` | Readiness 40–69 |
| `--readiness-low` | `#dc2626` | Readiness < 40 |

### Instrument set (training log, detail panel, workout form)

Deep-navy data readout: mono numerals, tinted tiles, a run-intensity ramp.
Used where numbers and session structure are the content.

| Token | Value | Usage |
|-------|-------|-------|
| `--ink` | `#0b1530` | Instrument headings + numeric values (navy) |
| `--ink-2` | `#5c6886` | Instrument secondary text (5.6:1 on white) |
| `--tile` | `#f7f9fd` | Stat-tile / strip background |
| `--mono` | `'JetBrains Mono', 'Courier New', monospace` | All numerals in the instrument surfaces |
| `--intensity-warmup` | `#bfdbfe` | Run segment: warm-up (timeline + dot) |
| `--intensity-easy` | `#bbf7d0` | Run segment: easy |
| `--intensity-tempo` | `#fde68a` | Run segment: tempo |
| `--intensity-intervals` | `#fca5a5` | Run segment: intervals |
| `--intensity-rest` | `#e2e8f0` | Run segment: rest |
| `--intensity-cooldown` | `#a5f3fc` | Run segment: cool-down |

Muted instrument labels use `--text-sub` (`#6b7280`, AA at 4.9:1). The earlier
`#8b95ad` failed WCAG AA on small text (3.0:1) and was retired.

## Typography (legacy)

- **Font family**: system-ui, -apple-system, sans-serif
- **Base size**: 14px
- **Scale**: 11px (micro) · 12px (small) · 13px (body-sm) · 14px (body) · 16px (lg) · 20px (xl) · 24px (2xl)
- **Weight**: 400 (body), 500 (label/medium), 600 (heading), 700 (bold metric)
- **Headings**: `font-size: 1.25rem; font-weight: 600; margin-bottom: 0.5rem`
- **Card titles**: `font-size: 0.875rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em`

## Spacing Scale

| Token | Value |
|-------|-------|
| `4px` | xs — icon gap, tight inline |
| `8px` | sm — input padding, chip gap |
| `12px` | md — card inner padding compact |
| `16px` | base — card padding, section gap |
| `24px` | lg — between cards |
| `32px` | xl — page section gap |
| `48px` | 2xl — major section break |

## Page layout rules (board 24d, #2358)

Apply to every page that stacks cards (Season, Home, and any new page).

1. **Two columns keep their width from top to bottom.** Below a full-width card, use two independent flex columns with fixed fractions (about 5 : 7), never a new grid row per pair of cards.
2. **Cards stack inside their own column.** A short card never leaves a hole beside a tall one, because the neighbour is a column, not a row.
3. **One element grows so both columns end on the same line.** Pick a chart (clamped, for example 220 to 420 px) or a list whose rows share the spare height; the bottom edges differ by 2 px at most. Layout code only measures and sets height; it never computes a domain number.
4. **A card uses its full width.** Step boxes fill the row, status or action sits on the right of its line, and buttons stay on one line (`white-space: nowrap`).
5. **One gap size: 16 px** between all cards, in rows and in columns.
6. **Under 1000 px: one column**, in reading order (Season: races, race detail, quality ladders, goal ladder).
7. **A row of cards has equal heights and every card fills its height.** No card has an empty area taller than 40 px at 1440 px; the flexible part (chart, radar, list) takes the spare height instead of leaving a hole. Home: Daily check-in, Fitness signal and Load balance.
8. **Buttons use the design-system classes** (`rv-btn`, `rv-btn--primary`, `rv-btn--secondary`, `rv-btn--sm`), never the browser's default grey button.
9. **No text under 12 px** (see Tokens).

## Page frame and words (#2381)

**One frame on every main page** (Home, Training Week/Log/Trends, Performance Season/Status, Check-in, Settings): title, one subtitle line, tabs, sync status and page actions, in that order and place. Tabs and sync status sit together in one `rv-toolbar-card`.

**Subtitle = today's date and the current phase** (`Thu 24 Dec · Build`), from `GET /api/page-frame` (`backend/services/page_frame.py`), painted by `frontend/js/page-frame.js` into `[data-page-subtitle]`. No race countdowns there; they live in the race cards. No date or phase maths in JS.

**Empty states:** one component (`RvWords.empty()` in `page-frame.js`, class `rv-empty`): a short reason and, when useful, one action. A dash means "no value" and is built with `RvWords.dash(why)`, which carries a `title` that says why. Durations use `RvWords.duration(min)`; short forms use `RvWords.term(word, short)`. A lone dash at the end of a row is removed.

**One word per idea.** On first use on a page show the short form in brackets, e.g. Fitness (CTL).

| Idea | Word | Short form |
|---|---|---|
| Long-term load | Fitness | CTL |
| Short-term load | Fatigue | ATL |
| Fitness minus fatigue | Freshness | TSB |
| Training stress | Load | TSS |
| Target for the week | Week target | |
| Predicted result | Estimate | |
| What the athlete aims for | Goal | |

Labels use sentence case. Dates: `Thu 24 Dec`. Durations: `45 min`, `1 h 05`, and `2:20:16` for race times.

**Raw names never show:** job names, prompt versions, enum values (`peak_hold`) and ids. Map them to words in the backend.

## Layout

- **Page max-width**: 1280px, centred
- **Grid**: 12-column, 16px gutters; cards span 3–6 cols on desktop, full-width mobile
- **Card**: `border-radius: 8px; border: 1px solid var(--border); padding: 16px; background: var(--surface)`
- **Sidebar nav**: 220px fixed left; collapses to icon-only on mobile

## Component Naming Conventions

- BEM-lite: `block-element--modifier` e.g. `readiness-card`, `readiness-card__score`, `readiness-card--loading`
- JS state classes: `is-active`, `is-loading`, `is-empty`, `is-error`
- Utility prefix: `u-hidden`, `u-sr-only`
- Page-scoped prefix matches route: `home-*`, `training-log-*`, `trends-*`, `calendar-*`, `weight-*`

## Chart Conventions

- Library: Chart.js (CDN)
- Grid lines: `rgba(0,0,0,0.06)`, no x-axis grid
- Tooltip: dark background `#1f2937`, white text, 12px, rounded 4px
- Line charts: `tension: 0.3`, point radius 3 on hover only
- Area fill: 15% opacity of stroke color

## Responsive Breakpoints (#2382)

| Name | Width |
|------|-------|
| phone | up to 640px |
| tablet | 641px to 1024px |
| desktop | from 1025px |

The v2, v3 and revamp styles use only `max-width: 640px`, `max-width: 1024px` and `min-width: 641px`/`1025px`. A component that needs its own point uses a container query (`@container`), not a new media width.

Phone page frame: 12px at the sides, 12px inside cards, 12px between cards. Navigation (Home, Training, Performance, gear) stays on one row from 360px. Drawers and dialogs fill the screen on phones with title and close fixed at the top, actions at the bottom, and respect the safe area. Segmented controls that do not fit scroll inside their own box.
