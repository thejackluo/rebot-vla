# ReBot review workbench design system

## Direction

A quiet, white research instrument, not a dashboard of cards or a marketing
landing page. Take the clarity, typography, and deliberate whitespace of
contemporary research labs as a reference, without copying their branding.
The recording is the primary visual material. Navigation and controls recede
around it. The interface should remain useful during a long annotation session.

Implementation: `02_episode_review/episode_review/static/index.html`,
`styles.css`, and the presentation helpers in `app.js`.

## Composition

- A solid white masthead with a compact wordmark and in-page navigation.
- One modest, upright editorial heading. No eyebrow, hero badge, oversized
  slogan, metrics strip, or decorative illustration.
- Desktop: a narrow recording index, a generous footage column, and a
  practical annotation column. Use structural rules between regions, not
  individual bordered/rounded containers.
- Recording checks, task errors, exports, and mock plans continue below the
  footage. The content is a continuous workbench, not an identical card grid.
- Source metadata, complete trace plots, voice notes, and detailed error entry
  use native disclosures. Preserve access to every existing control.
- Below 1180 px the annotation column moves below the footage; below 760 px
  all regions become one column and the recording index initially collapses.
  The recording selector stays immediately available above the footage.
  No fixed-width controls or document overflow.
- Page margins: 40 px desktop, 24 px tablet, 20 px mobile. Maximum content
  width: 1600 px. Desktop gutters: 32 px. Section separation: 48–64 px.

## Typography

Use local/system fonts only. The application must work offline without a font
CDN, package installation, or a delayed font swap.

- `--font-sans`: `"Helvetica Neue", Helvetica, Arial, sans-serif`.
- `--font-editorial`: `Georgia, "Times New Roman", serif`. Use only for the
  upright page heading; never italic display type.
- `--font-mono`: `"SFMono-Regular", Consolas, "Liberation Mono", monospace`.
  Use for time, source identifiers, revisions, and data values, not prose.
- Size tokens: `--text-xs: 13px`, `--text-sm: 14px`, `--text-base: 16px`,
  `--text-lg: 18px`, `--text-section: 22px`, `--text-title: 36px`.
  Mobile title: 30 px. Do not add smaller interface text.
- Prose line height: 1.6; labels/data: 1.45; headings: 1.15–1.3.
  Normal letter spacing. No all-caps body text or tightly tracked headings.
- Prose should generally stay within 65 characters per line. Long identifiers
  wrap within their own region and are never allowed to widen the page.

## Color tokens

Define these in the stylesheet's `:root`. Canvas drawing reads the same tokens
through computed styles; do not maintain a second hardcoded JavaScript palette.

- `--paper: #ffffff`: page and primary surfaces.
- `--ink: #1c211f`: primary copy and main actions.
- `--muted: #5f6964`: secondary copy. Never reduce opacity for body text.
- `--faint: #f4f6f4`: restrained field and selection backgrounds, not beige.
- `--line: #dce1dc`: structural rules.
- `--line-strong: #aeb8b0`: field boundaries and hover states.
- `--accent: #2e624c`: focus, active camera underline, chart cursor.
- `--good: #246044`, `--good-bg: #f0f6f2`: evaluated positive state.
- `--warn: #80551e`, `--warn-bg: #faf4e8`: uncertainty or attention required.
- `--bad: #a43434`, `--bad-bg: #fbefee`: rejection or failure.
- `--video-bg: #18201c`: media-only letterboxing; never the site background.
- `--overlay: rgb(28 33 31 / 32%)`: blocking navigation dialog only.
- Chart series: `--trace-1: #37645a`, `--trace-2: #596f9b`,
  `--trace-3: #92733f`, `--trace-4: #80647f`. These distinguish data series,
  not decorative categories. Individual channel labels and units are required.

Status always has a readable text label. A successful recording check is not
task success, annotation approval, training eligibility, or execution permission.

## Controls and surfaces

- No cards, nested cards, gradients, grid-pattern backgrounds, glass blur,
  shadows, neon, decorative accent borders, or pill collections.
- No rounded content containers. Control corner radius: 2 px. Media, rows,
  tables, and dialogs: 0 px. Do not introduce other radius values.
- Main action: near-black fill and white text. Secondary actions: white,
  structural outline or quiet text. Minimum control height: 40 px; mobile
  primary controls: 44 px.
- Fields have visible labels, a pale neutral fill, and a simple boundary.
  Do not use placeholder copy as the only label.
- Selected recording: neutral full-row fill, strong text, and a distinct index.
  No side-tab accent, inset glow, or isolated rounded tile.
- Native details/summary controls are the default disclosure mechanism.
- Lists use whitespace and horizontal separators. Tables use clear headers
  and horizontal rules; a data table is not a card.
- Dialogs may have a plain white rectangular surface over the single overlay.
  This is a functional blocking surface, not a reusable decorative card.

## Charts and footage

- Do not crop or color-treat source footage. Preserve the bounded segment,
  camera mapping, actual aspect ratio, error handling, and original evidence.
- Plot on white with muted structural rules and the documented series colors.
  Label each channel and unit; state that vertical scales are independent.
- Show time in seconds, preserve missing-sample gaps, and retain source order.
- A compact recording index is a navigation ordinal, not a fabricated native
  episode index. The actual index/key stays in the source details.
- Do not fabricate task text, outcomes, labels, footage, or performance metrics
  to make the page appear populated.

## Accessibility and motion

- Semantic landmarks, ordered heading levels, visible field labels, a skip
  link, keyboard-operable native controls, and an obvious 2 px focus outline.
- Use `aria-current` for the active recording; don't rely on color alone.
- Keep contrast readable on white, including secondary explanations and states.
- No entrance animation, marquee, pulse, blinking cursor, or ornamental motion.
  Limit hover feedback to color/border changes and respect reduced motion.
- At narrow widths, controls wrap without clipping; long tables/code can scroll
  inside their own region. Do not hide content to conceal layout bugs.

## Copy

Describe the actual operation: “Save draft”, “Run validation”, “Preview export”.
Use short explanations near the affected control, and technical detail only
where it helps a decision. Avoid marketing claims, repeated task text in every
navigation row, artificial urgency, and excessive warnings repeated in one region.
Keep important uncertainty and mock/no-execution boundaries explicit.

## Acceptance checks

1. The first screen prioritizes a real recording, camera choice, and labeling.
2. No gradients, shadows, card grids, decorative borders, or remote font loads.
3. All prior control IDs and API behavior remain intact.
4. Check desktop and a 390 px viewport: no horizontal document overflow,
   clipped controls, or headings covered by the sticky masthead.
5. Check recording/camera changes, playback, text save, validation, export
   preview, disclosures, keyboard focus, and browser console errors.
6. The chart uses the stylesheet tokens and redraws when its disclosure opens.
7. Run the review and launcher regression tests. Device/microphone acceptance
   remains a separate check, not a visual-design success claim.
