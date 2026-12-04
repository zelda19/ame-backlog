# Schema

(Write "Not applicable" if there is no persistent data or API.)

## Models
| Model | Fields | Notes |
|---|---|---|
| Game | Local ID, title, source, type, status, backlog membership, hidden, rating, notes | Title is not identity; Steam appid is unique when present. Manual entries require explicit linking. |
| Steam state | Appid, presence, cumulative minutes, bound account, last positive observation | Missing minutes are unknown and preserve prior minutes. GetOwnedGames never establishes absence or a successful full sync. |
| Local play and install state | Manual hours, detected state, manual override, paths | Manual hours are separate from synced cumulative minutes; missing drives produce unknown detection state. |
| Purchase | Amount in centavos or unknown, gift direction, optional game link | Zero differs from unknown; repeated purchases are retained. A gift sent counts as spending, not ownership; a gift received has zero personal spend. |
| Import provenance | SHA-256 of ordered canonical rows, 1-based row occurrence, original input row and edited title/annotations | Retain repeated occurrences. A same-list imported position cannot be added again; skipped positions are not recorded. |
| Deleted appid | Steam appid | Remember deletion for subsequent sync. |
| Settings | Search, source/status/backlog/install/type filters, sort, show-hidden flag | Phase 1 stores these in the XDG configuration directory. |

Phase 1 stores manual installation state and path only, plus the last completion
date (retained on requeue). Its version 1 JSON snapshots contain game records
and deleted app IDs. Restore validates the schema and identities before mutation,
then makes a recovery snapshot and replaces records in a SQLite transaction.

Phase 2 adds purchases to SQLite and version 2 JSON snapshots. Version 1
databases migrate in place; version 1 snapshots restore with no purchase
records and retain the replaced state in a version 2 recovery snapshot.
Deleting a linked game clears the affected purchase link without deleting the
purchase. A DLC can link to a DLC entry, a base game as parent, both, or neither.
Price sorting uses known linked personal spend (highest first, unknown last).

Phase 3 migrates SQLite to v3 and adds Steam and detection state to v3
snapshots. Positive observations store the account, UTC time and response row
count separately from any legacy sync metadata, which is retained for
compatibility and is not proof of completeness. Restore accepts v3 snapshots
from before this separation as well as v1 and v2 snapshots.

## Relationships
- A game can have multiple purchases; purchases can remain unlinked. Steam appids identify Steam entries, not titles. Explicitly link manual entries.

## API contracts
- Steam uses `GetOwnedGames` and the authentication decision in the [TRD](02-trd.md). Count, overlap and a known owned app are safeguards, not a completeness signal.
- Purchase input: parse the rightmost qualifying hyphen amount, allowing optional cents, case variations, and annotations. Edit invalid rows to enter an unknown amount (blank) or known zero (`0`). Confirm DLC parent links and gifts before commit.
- Canonical lists ignore BOM, blank lines, whitespace runs and case. Across different lists, normalized raw text or matching title/amount (original or corrected) flags a possible overlap. These are review hints, not identities; users may keep legitimate repeat purchases. No fuzzy title matching is performed.
