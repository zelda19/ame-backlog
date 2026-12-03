# Design

(Write "Not applicable" for non-UI projects.)

## Screens
- Open to a full-width Backlog by default. Provide library and backlog views, list/details, purchase preview, sync and detection results, statistics, and backup/restore flows.
- Future usability design: use full width without a permanent sidebar. Show the view name and count in the header, with visible Backlog, Library, and Installed navigation. Support 80x24 and larger terminals.

## Components
- Show active filters. Support title/notes search and the filters and sorts in the [PRD](01-prd.md); remember settings.
- Provide a random unfinished backlog picker with optional installed-only selection.
- Future design: provide a discoverable, keyboard-focusable Actions menu and a compact contextual footer; retain shortcuts. Use a consistent hierarchy for details, editing, import, and spending.
- Distinguish an empty Backlog with **Choose from Library** from a filtered list with **Clear filters**.

## Visual rules
- Future design: use cornflower blue (`#6495ED` where supported) as a consistent accent while respecting theme backgrounds and contrast in light, dark, and limited-color terminals. Typography and spacing: TBD.

## Accessibility
- Support arrows or `j`/`k`, Enter, Esc, `/` for search, and `?` for help. Future design: use named controls, optional mouse support, predictable Tab/Shift+Tab focus, and noncolor focus and status cues. Esc goes back or cancels and returns focus; do not silently lose edits.
