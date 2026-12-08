# Design system

BriefReady is a working document, not a marketing page. The interface should feel like an editor's desk: warm paper,
white sheets, charcoal ink, and colour only where it carries meaning. All values live in
[`public/css/tokens.css`](../public/css/tokens.css); components are in `components.css` and page layout in `app.css`.
Nothing is built: the CSS files are served as they are.

## Principles

1. **Colour means status.** Green, amber, red, purple and blue each name one state. Nothing is coloured for decoration, and every state also has a text label and an icon, so colour is never the only signal.
2. **The client's words look different from ours.** Quotations and the brief are set in a serif (Newsreader); the interface is in IBM Plex Sans; character positions and counts are in Plex Mono or tabular numerals.
3. **Only real data.** No placeholder charts, sample metrics or decorative illustrations. A number on screen is a count of something in the current brief.
4. **Quiet by default.** Thin rules instead of heavy cards, one accent colour (deep teal) for actions and the current place.

## Colour

| Token | Value | Use |
|---|---|---|
| `--bg` | `#f5f3ee` | Page background |
| `--surface` | `#ffffff` | Documents, panels, inputs |
| `--ink` | `#1c1d1c` | Text |
| `--muted` | `#5b6266` | Secondary text (5.3:1 on `--bg`, 5.9:1 on white) |
| `--faint` | `#6c7174` | Counts and minor labels (4.5:1 or better on `--bg` and `--surface`) |
| `--accent` | `#17606f` | Primary actions, current view, focus ring |
| `--confirmed` | `#2e6a45` | Confirmed, client wording |
| `--unclear` | `#855508` | Unclear, unresolved |
| `--missing` | `#9a3a29` | Missing; also errors |
| `--conflict` | `#773c6a` | Conflicts and items needing review |
| `--user` | `#3b5687` | Added by you, awaiting confirmation |

Each status has a `-soft` background and a `-line` border variant. Text contrast is checked by axe in the test suite
(`tests/e2e/test_accessibility.py`), in every main state and at phone width.

## Type

| Token | Size | Use |
|---|---|---|
| `--text-2xs` | 11px | Overline labels (uppercase, tracked) |
| `--text-sm` | 13px | Metadata, hints |
| `--text-base` | 14px | Interface default |
| `--text-md` | 16px | Client text, brief entries |
| `--text-xl` – `--text-3xl` | 22–36px | View titles (serif) |
| `--text-4xl` | 48px | Presentation only |

Fonts are self-hosted WOFF2 files in `public/fonts/` (SIL Open Font License, included), so the strict content security
policy (`font-src 'self'`) holds and no request leaves the server.

## Spacing, shape and motion

- Spacing follows a 4px scale (`--space-1` … `--space-16`).
- Radii are small (`--radius-xs` 3px to `--radius-lg` 10px). Shadows are used only for floating things: menus, dialogs, the toast, the evidence drawer.
- Motion is short (`--dur-fast` 110ms, `--dur` 170ms, `--dur-slow` 260ms) and only shows a change of state: a drawer opening, a toast arriving, a switch moving. With `prefers-reduced-motion: reduce`, every transition and animation is turned off.

## Components

| Component | Classes | Notes |
|---|---|---|
| Button | `.btn` + `-primary`, `-secondary`, `-ghost`, `-danger`, `-sm`, `-lg`, `-icon` | Icon-only buttons always have `aria-label` and a tooltip (`data-tip`) |
| Status badge | `.badge-confirmed`, `-unclear`, `-missing`, `-tension`, `-user`, `-edited` | Icon + text |
| Priority badge | `.badge-critical`, `-high`, `-medium`, `-low` | |
| Segmented filter | `.segmented` > `.chip[aria-pressed]` | Counts in `.chip-n` |
| Switch | `label.switch` > `input[role=switch]` + `.switch-track` | A real checkbox underneath |
| Menu | `.menu` | Arrow keys, Escape and outside click (`bindMenu` in `ui.js`) |
| Dialog | `.dialog-backdrop` > `.dialog` | Focus is trapped and returned; the page behind is inert (`openDialog`, `confirmDialog`) |
| Toast | `#toast` | `role=status`, polite |
| Timeline | `ol.timeline` > `.tl-item.tl-client` / `.tl-you` / `.tl-analysis` | Who made each change, in words |
| Empty state | `.empty` | Says what will appear and how |

DOM is built with `h()` in `public/js/dom.js`, which only ever creates text nodes, never HTML from strings.

## Layout

The workspace is a three-column grid: sidebar (216px), main column (up to 880px of content) and the evidence rail
(404px). Breakpoints:

| Width | Change |
|---|---|
| < 1600px | Brief outline hidden |
| < 1280px | Evidence rail becomes a drawer (the **Evidence** button, or `e`) |
| < 900px | Sidebar becomes a horizontal step bar |
| < 640px | Header wraps; the evidence panel opens as a bottom sheet; rows stack |

The app is tested for horizontal overflow at 320px.

## Logo

The mark (a teal magnifier with a check) is in `public/img/briefready-mark.png`, the favicon in `public/img/favicon.png`,
and an RGB copy for PDF and Word exports in `briefready/assets/mark-rgb.png`.
