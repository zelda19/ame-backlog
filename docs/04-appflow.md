# App flow

## Entry points
- `ame-backlog` opens the default Backlog. `ame-backlog --demo` uses an in-memory fictional library; it does not load or save preferences and disables file backup and restore.

## Journeys
1. Add or sync library entries -> opt in to backlog -> select, update, or requeue a game. Completion and dropping remove membership; removing membership alone leaves status unchanged.
2. Paste or load TXT purchases -> parse and preview -> edit, link, leave unlinked, or skip rows -> review overlaps -> commit atomically.
3. Request a sync -> validate the full account response -> apply it transactionally. Never delete entries; remember deleted appids. Replace cumulative playtime, preserve prior minutes when missing, and keep manual hours separate.
4. Request install detection -> scan native, Flatpak, and additional roots read-only -> review results alongside manual paths and overrides. A missing drive means unknown, not uninstalled.
5. Back up before bulk work -> validate any restore -> retain a recovery copy.

Future usability requirements:
- Offer explicit **Add to Backlog**, **Remove from Backlog**, and **Mark Completed** actions. Confirm completion with feedback and keep the game discoverable in Library.
- Offer **Paste text** and **Open TXT file**. In preview, show ready, need match, and already imported counts; provide a way to reach the next ambiguous row and an **Import N purchases** action. Cancel writes nothing.

## Navigation
Use arrows or `j`/`k` to move, Enter to select, Esc to go back, `/` to search, and `?` for help. List and details support library and backlog work.
The future design adds visible view navigation, named controls, a focusable Actions menu, and a contextual footer. Tab and Shift+Tab move focus predictably; Esc backs out or cancels and returns focus. Mouse use is optional.

## Error paths
- A failed, partial, or ambiguous empty sync response must not clear data, mark entries absent, or update last-success time. The full-response validation contract remains TBD.
- If private library or playtime access is unsupported, discuss alternatives before choosing one. Do not assume DLC or free-license completeness.
- Confirm deletion and hiding. Keep spending records when games are unlinked.
- Invalid purchase rows remain available for correction or skipping before commit. Resolve overlapping lists through review rather than silent deduplication.
- Future design: make errors and confirmations actionable and avoid silently discarding edits.
