# BriefReady design system

The workspace pairs a working document with the evidence behind it. The landing page shows the same relationship between a client message and the findings beside it. Both use the same fonts, colour roles and interaction states.

## Where to make changes

| File | Responsibility |
|---|---|
| [tokens.css](../public/css/tokens.css) | Local font faces, semantic colours, sizes, spacing, borders, elevation, motion and panel dimensions |
| [components.css](../public/css/components.css) | Shared controls, labels, tables, tooltips, switches, status announcements, focus indicators and reduced motion |
| [app.css](../public/css/app.css) | Workspace shell, evidence, brief, questions, replies, history, presentation and print |
| [landing.css](../public/css/landing.css) | Landing page, annotated example, live analysis and walkthrough |

Flask serves these files directly. Load tokens before components, then add the page stylesheet. Reuse a semantic token for a new component. Change a shared token only when the corresponding state should change throughout the product.

## Paper and ink

| Token | Value | Meaning |
|---|---|---|
| `--bg` | `#f7f7f2` | Page background |
| `--surface` | `#ffffff` | Documents, panels and fields |
| `--ink` | `#172420` | Headings, client quotations and body text |
| `--muted` | `#535f5b` | Explanations |
| `--faint` | `#606c67` | Secondary metadata |
| `--line` | `#dcdfd8` | Rules between entries |
| `--accent` | `#075951` | Primary action, focus, source selection |
| `--binding` | `#103d38` | Navigation rail, meeting cover and Answer-Back example |
| `--marker` | `#bcedcb` | Current position and primary action on dark surfaces |
| `--confirmed` | `#126241` | Stated by the client |
| `--unclear` | `#85500a` | A phrase needs clarification |
| `--missing` | `#a33434` | An absent decision or retracted item |
| `--conflict` | `#863e32` | Statements to compare |
| `--user` | `#365881` | A team addition awaiting confirmation |

Pair status names with their soft fill and line tokens. Preserve the visible wording of every status. The selected requirement has an edge marker and corresponding outline in the source. Keep a missing decision unquoted. An edit, a client quotation and a recorded sign-off are three distinct things.

## Type and spacing

Use Newsreader for document titles, quotations and long-form editing. Use IBM Plex Sans for navigation and controls. Reserve IBM Plex Mono for source positions, step numbers and compact labels. The WOFF2 files and SIL Open Font License texts are in [public/fonts](../public/fonts). All requests stay on the current origin.

| Token | Default size | Typical use |
|---|---|---|
| `--text-2xs`, `--text-xs` | 12, 13 px | Labels, counts and offsets |
| `--text-sm`, `--text-base` | 14, 15 px | Hints and interface text |
| `--text-md`, `--text-lg` | 16, 19 px | Reading and editing |
| `--text-xl`, `--text-2xl`, `--text-3xl` | 24, 34, 42 px | Section, view and document headings |

The scale is relative to the browser’s base font size. Use a 4 px spacing unit. Group text and icons with 4–8 px gaps, give rows 12–16 px insets and separate document sections by 24–40 px. The radius scale is 3, 5, 7 and 9 px. Use fine rules between related rows, paper elevation for document surfaces and stronger shadows for overlays.

## Interaction patterns

| Element | Pattern |
|---|---|
| Actions | Combine `.btn` with `.btn-primary`, `.btn-secondary`, `.btn-ghost` or `.btn-danger`. Give icon controls an accessible name even when a label is hidden. |
| Forms | Use a visible label and associated hint. Keep error messages in the live region. The switch wraps a native checkbox. |
| Requirements | Use `.item.selected` and `mark.hl-selected` together. Keep the source text and offsets intact. |
| Review | Keep previous wording muted, pending changes amber and applied updates green. Include the change type and both quotations. |
| Filters and tabs | Retain button or tab semantics, counts, pressed or selected state and the active underline. |
| Tables | Preserve captions and header scope. Keep wide audit data in the labelled, focusable `.table-wrap` region. |
| Dialogs and menus | Reuse the existing handlers in `ui.js`. Keep Escape, focus transfer, keyboard movement and focus return. |
| Feedback | Announce progress, errors and confirmations. Suppress the trailing workspace toast in a client presentation. |
| Motion | Use the 130, 170 and 225 ms durations for feedback, selection and overlays. Shared reduced-motion rules disable transitions and animation. |
| Landing page | Annotated example findings are toggle buttons. The live demo requests rules-only analysis. The walkthrough pairs native disclosure controls with lazy-loaded workspace excerpts. |

## Responsive layout

The shell retains the 216 px navigation rail, up to 880 px of main content, and the 404 px evidence rail. The editor shows its outline from 1600 px. Below 1280 px, evidence opens in a drawer. At 1080 px and below, intake guidance follows the form. At 900 px and below, navigation becomes a horizontal strip. At 640 px and below, the app header wraps and evidence opens as a bottom sheet. The landing example stacks independently at 730 px.

## Identity

[The screen mark](../public/img/folio.svg) combines a B with a quotation and underline. The header, favicon and presentation use this small SVG. Existing export graphics and document generation remain unchanged. See the [visual review](visual-overhaul.md) for validation and preview instructions.
