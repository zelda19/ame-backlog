# Steam API and VDF parser evidence — 2026-12-02

## Scope and outcome

Evidence for the two outstanding Phase 0 investigations in `docs/06-plan.md`.
This report does not tick plan boxes, install dependencies, implement anything,
or repeat account probes. Only public, unauthenticated HTTPS GETs were made;
upstream source was read as text, never executed. No local Steam files were read.

- **Steam investigation complete with documented limits:** retain the approved
  personal-owner-key approach, using the public host, HTTPS and a session-only
  header. Do not interpret an inconclusive response as absence.
- **Parser evaluation complete; integration validation still pending:**
  recommend **srctools 2.7.0** among these two if maintained upstream support is a
  requirement. It has recent activity and explicit modern-Python metadata.
  `vdf` is substantially smaller, but available evidence does not establish
  current maintenance. Neither parser has been installed or tested here.
- This is an evidence-based recommendation, not approval to install or a claim
  that Phase 0 or the eventual application is fully verified.

## Source access and provenance

All successful sources below were actually retrieved on 2026-12-02. Release
dates are publisher-upload metadata, not inferred from this access date.
GitHub latest-commit evidence is a dated activity signal, not a support promise.
PyPI metadata is publisher-supplied; source observations are distinguished from
documentation promises. Tagged source is linked for reproducibility.

### Valve sources successfully accessed

- [V1: Web API Terms of Use](https://steamcommunity.com/dev/apiterms)
  (page says last updated July 2010).
- [V2: Authentication using Web API Keys](https://partner.steamgames.com/doc/webapi_overview/auth).
- [V3: IPlayerService](https://partner.steamgames.com/doc/webapi/IPlayerService).
- [V4: Web API Overview](https://partner.steamgames.com/doc/webapi_overview).
- [V5: Error Codes & Responses](https://partner.steamgames.com/doc/webapi_overview/responses).

### Parser sources successfully accessed

- [P1: vdf PyPI metadata](https://pypi.org/pypi/vdf/json).
- [P2: srctools PyPI metadata](https://pypi.org/pypi/srctools/json).
- [P3: vdf latest commit query](https://api.github.com/repos/ValvePython/vdf/commits?per_page=1):
  [d762926](https://github.com/ValvePython/vdf/commit/d76292623e326fb165fe3bdb684832cdf30959d4),
  2022-03-17, “Add py3.10 for testing (#47)”.
- [P4: srctools latest commit query](https://api.github.com/repos/TeamSpen210/srctools/commits?per_page=1):
  [2f15a30](https://github.com/TeamSpen210/srctools/commit/2f15a30c9ffeebe75e4887735354d70a97c43e93),
  2026-11-29, “Fix requirement”.
- [P5: vdf 3.4 parser](https://raw.githubusercontent.com/ValvePython/vdf/v3.4/vdf/__init__.py).
- [P6: vdf 3.4 packaging](https://raw.githubusercontent.com/ValvePython/vdf/v3.4/setup.py).
- [P7: vdf license](https://raw.githubusercontent.com/ValvePython/vdf/v3.4/LICENSE).
- [P8: srctools 2.7.0 packaging](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/pyproject.toml).
- [P9: srctools KeyValues parser](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/src/srctools/keyvalues.py).
- [P10: srctools tokenizer](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/src/srctools/tokenizer.py).
- [P11: srctools native build](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/meson.build).
- [P12: srctools build option](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/meson.options).
- [P13: srctools license](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/LICENSE).
- [P14: bundled libsquish license](https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/src/libsquish/LICENSE.txt).
- [P15: tagged repository tree](https://api.github.com/repos/TeamSpen210/srctools/git/trees/v2.7.0?recursive=1).

### Unavailable sources and exact outcomes

- `urllib.request.urlopen('https://developer.valvesoftware.com/wiki/Steam_Web_API#GetOwnedGames_(v0001)', timeout=30)`
  returned an HTML **“Making sure you're not a bot!”** Anubis challenge, not
  the requested article. No challenge solving, browser workaround or retry.
  Historical claims about an own-key private-data exception from that wiki
  are **not verified by this research**; this is also a community-editable
  source, not equivalent to a Steamworks API contract.
- Requests for tagged srctools `setup.py` and `meson_options.txt` at
  `https://raw.githubusercontent.com/TeamSpen210/srctools/v2.7.0/`
  each returned `HTTPError HTTP Error 404: Not Found`. These were absent paths,
  not permission denials. Tagged packaging and tree evidence instead identify
  `pyproject.toml` and `meson.options`, both successfully read.

## Steam findings

### Terms, secrets, distribution and limits

**Documented (V1):**

- The API is free, but Valve may change or terminate it or individual access.
- Section 2 requires keeping the API key confidential and not sharing it with
  third parties; the license is personal and specific to the application.
  Section 13 prohibits transferring, assigning or delegating the terms/key.
- Section 2 requires a privacy policy for nonpublic end-user data, retrieval
  only as requested by the user, disclosure of stored Steam data and storage
  countries, and provision of data on appropriate “as is” terms.
- Never intercept or store the user's Steam password.
- The stated ceiling is **100,000 Web API calls per day**. This is not a
  guaranteed sustainable request rate or immunity from other throttling.
- Sections 7–8 disclaim accuracy and uninterrupted/error-free service.

**Documented (V2, V4):** keys can be sent in `x-webapi-key`; key-bearing
requests should use HTTPS. Publisher keys must be stored securely, originate
from secure publisher servers and must not ship with game clients. This
publisher-specific restriction must not be misquoted as a prohibition on an
owner entering their own standard user key into their personal application.
The general confidentiality restriction still applies to that user key.

**Project action:** retain session-only owner-key input, no secrets in URLs,
logs, persistence, backups, source, screenshots or distributed binaries.
Ship no shared developer key. Session-only storage is our stricter safeguard,
not an explicit universal Valve requirement. Include the required privacy/data
storage disclosure and disclaimers before release; do not invent a personal-use
exemption. This report is not legal advice or a legal-compliance certification.

### Endpoint and request scope

V4 identifies `api.steampowered.com` as the public API host. The partner host
requires a **publisher** key even for otherwise public methods; wrong-key 403s
there incur strict IP rate limits. Therefore use:

`https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/`

Do not copy the partner host shown in V3 into the personal-key application.
V3 recommends `input_json` for Service methods; V4 also documents GET/POST
parameters and the JSON form. Keep the key in its approved header.

V3 documents:

- Games are returned if the player's owned games/game details are visible
  to the caller.
- `include_appinfo` requests name/icon details.
- Free games are excluded by default; `include_played_free_games` includes
  free games **the user has played**.
- `appids_filter` restricts the result set. A filtered query must never drive
  missing flags for the whole library.

**Unspecified in these accessed official pages:** complete DLC inventory,
all unplayed free licenses, a complete license ledger, explicit guarantees
for hidden/private individual games or private playtime, a universal
own-user-key exception, and exhaustive endpoint response schemas.
Absence of a guarantee is not proof the API never returns a particular item.
Do not claim full DLC/free-license coverage. Manual records remain necessary.

V3's separate `GetSingleGamePlaytime` requires the key to be associated with
that app ID. It is not a documented universal personal-key fallback for all
games; do not broaden scope to it.

### Privacy: observations versus contract

`docs/06-plan.md` records user-reported successful owner-key probes, including
private Game details, 100 games and positive minutes, and a known-app match.
Those are **user-observed, account-specific results**. This researcher did not
see raw responses, execute probes, verify completeness or test other accounts.
The successful observation supports the agreed feasibility choice but does
not override visibility qualifications or establish an official guarantee.

### Empty, incomplete and unavailable responses

V5 documents JSON as the default and HTTP statuses including 200 success,
400 invalid request, 401/403 access denied (“Retrying will not help”),
429 throttling, 500 error and 503 unavailable. It says the API *attempts*
appropriate HTTP statuses. It does not define GetOwnedGames-specific
empty/private/incomplete response distinctions or a completeness certificate.

**Conservative integration policy, not an upstream guarantee:**

1. Network/TLS failures, invalid JSON, missing/invalid response structure,
   access denial and unavailable service leave existing records, totals,
   successful-sync time and missing flags unchanged. Report failure clearly.
2. `{}`, missing games data, ambiguous empty results, count/list mismatch,
   duplicate/invalid app IDs, filtered requests or suspected partial responses
   are inconclusive. **Do not create missing flags from inconclusive data.**
   Do not silently convert missing playtime to zero.
3. Validate a full-scope request and response before reconciliation. An
   internally consistent count is useful validation, not proof of all licenses.
   When classification remains uncertain, retain state and explain it.
4. In a validated successful full-scope snapshot, any absence label means
   only “not returned by latest sync”, never “not owned”. Preserve all local
   metadata and backlog membership. No automatic deletion.
5. A credible zero-game result should require an explicit, validated empty
   interpretation before applying absence labels; until supported, treat it as
   inconclusive. No extra account probes are required by this research.
6. Keep library/playtime sync user-triggered. Do not retry 401/403 automatically.
   On 429/503, stop and explain when retrying may be appropriate; do not loop.

## Parser comparison

| Concern | ValvePython/vdf 3.4 | srctools 2.7.0 |
|---|---|---|
| Latest published release observed | 2021-05-22 (P1) | 2026-05-02 (P2) |
| Latest default-branch activity observed | 2022-03-17 (P3) | 2026-11-29 (P4) |
| Python compatibility evidence | No `Requires-Python` constraint; release classifiers 2.7, 3.4–3.9. Later commit adds 3.10 testing. No verified current-Python run here. | `Requires-Python >=3.9`; published CPython wheels include 3.9–3.14 and PyPy 3.11. README says 3.8+, conflicting with authoritative install metadata: use >=3.9. |
| Runtime requirements | No declared third-party runtime requirements; pure-Python universal wheel (P1, P6). | `attrs>=22.2.0`, `typing_extensions>=4.12.0`, `useful_types>=0.1.0`; `exceptiongroup>=1.2.0` on Python <3.11 (P2, P8). |
| Optional requirements | No extras in inspected setup (P6). | Tagged source declares `wx = ["wxPython"]` for VTF support. Retrieved PyPI `requires_dist` did not list that extra. Do not install GUI extras for KeyValues (P2, P8). |
| Native footprint | No native extension declared (P6). | Platform wheels include accelerated components; source build uses Meson, meson-python, Cython, C/C++, and bundled quickhull/libsquish (P8, P11). `build_extensions` defaults true (P12). |
| License | MIT, retain notice (P7). | MIT; top-level license excludes libsquish, whose own retrieved license is also MIT-style with its own copyright notice (P13–P14). Not a full transitive license audit. |
| Scope | Focused VDF serialization library, KV1 supported; KV2/KV3 explicitly unsupported (P1). | Broad Source-engine toolkit; KeyValues1 parser is only one portion (P2). |

The srctools tokenizer has a Python fallback when the accelerated module cannot
be imported (P10). This **does not mean its default installation is pure Python**
or that turning extensions off avoids all build tooling: the build project
declares C/C++/Cython languages before the option branch. Prefer a compatible
published wheel; do not initiate a compiler/toolchain installation implicitly.
No memory, speed, installation-size or battery measurements were performed.

### Relevant text parsing behavior

Both expose nested text KeyValues parsing suitable in principle for the
structure of `libraryfolders.vdf` and `appmanifest_*.acf`. Neither retrieved
source promises semantic validation of Steam's current manifest schema.
App IDs, path fields, library layout variants and installation state are
application responsibilities, not solved by successful syntax parsing.

**vdf — source observations (P5), documented duplicate API (P1):**

- `load`/`loads` accept text; caller controls file decoding. Leading Unicode
  BOM characters are stripped. No general encoding auto-detection guarantee.
- `escaped=True` expands recognized C-style escapes including backslash and
  quote; unknown escapes are not matched by its unescape replacement.
- Default `dict` loses duplicate scalar keys; duplicate blocks merge by
  default. Use `VDFDict` with `merge_duplicate_keys=False` to preserve duplicates
  for validation instead of silently selecting or combining them.
- Several malformed/truncated cases raise `SyntaxError`, including unclosed
  quotes/blocks and excess closing braces. Wrong argument types raise TypeError.
- It is not a strict full-file validator: source branches skip lines beginning
  with `/`, accept opening-brace lines without balancing checks there, and stop
  after the first matched pair on a line. Do not assume every malformed suffix
  is rejected. This is code inspection, not an executed regression result.

**srctools — documented source API and implementation (P9–P10):**

- `Keyvalues.parse` accepts a string or iterable of strings; bytes are rejected
  by the tokenizer with a decode-first TypeError. Caller chooses decoding.
  The tokenizer ignores BOM on the first line; streaming decode errors are
  wrapped as a tokenizer error. Pre-decoding can raise UnicodeDecodeError.
- `allow_escapes=True` is default; recognized escapes are expanded and unknown
  escapes preserve the backslash. Escape handling can be disabled explicitly.
- Children are stored as a list, retaining repeated keys. Names have casefolded
  lookup and original spelling available. Avoid converting to a plain dict
  before duplicate/conflict validation.
- `KeyValError` derives from `TokenSyntaxError`. Inspected code rejects excess
  closing braces, missing block openers at EOF, unclosed blocks and unterminated
  quoted strings. Errors can identify filename and line.
- Parsing options matter: `single_line=False` rejects multiple pairs on one
  line; its docstring warns enabling that option catches missing quotes later,
  if at all. `newline_values=True` permits multiline string values.
- These are upstream behavior descriptions and inspected branches, not proof
  that every adversarial input is rejected or Python/native implementations
  behave identically. Fixtures must establish the chosen configuration.

### Recommendation and pending isolated checks

Choose **srctools** from these two when maintenance is non-negotiable: recent
release/activity, modern interpreter metadata and structured error/duplicate
handling outweigh its larger package for this deadline. Use only its public
KeyValues API; no wrapper framework, native build work, GUI extras or copied
parser. Pin the evaluated release when implementation/dependency approval is
granted. This is the smallest suitable *maintained* option of the two evaluated,
not a claim that it is the smallest package available anywhere.

`vdf` remains the leaner dependency, but choosing it means explicitly accepting
stale release/activity evidence and validating current Python compatibility and
its permissive parsing. Do not describe it as actively maintained on this evidence.

Before adoption, approved isolated tests should cover:

- Synthetic modern nested and legacy flat library records; native/Flatpak
  configured roots and multiple libraries without inspecting real installs.
- Unicode names/paths, UTF-8 with/without BOM, escaped backslashes/quotes,
  unknown escapes, CRLF, comments and whitespace. Start with explicit strict
  UTF-8/BOM-aware decoding; report unsupported encoding rather than replace bytes.
- Duplicate scalar/block/path/app-ID entries: preserve for detection, reject
  conflicting identity/path information instead of silently overwriting.
- Empty files, missing braces/quotes, trailing junk, truncated concurrent
  writes, unexpected schema/types and bounded input sizes.
- Missing, unreadable or disconnected roots yield unknown/unavailable, never
  automatic uninstalled status. A manifest alone is not proof of a runnable,
  completed installation. Never change local Steam files.
- Installed-state reconciliation only after a valid read of the relevant
  available root. One failed root must not erase another root's positive evidence.

## Verification and limitations

Research retrieval used `curl --fail --silent --show-error --location --max-time 30
https://steamcommunity.com/dev/apiterms` (exit 0), and in-memory Python stdlib
`urllib.request.urlopen(url, timeout=30)` GETs for the linked upstream docs,
metadata and tagged source. JSON was parsed for metadata; HTML was reduced to
text with HTMLParser. These commands did not import or execute upstream code.
Failures/challenge content are recorded above; no access control was bypassed.

Only this new report is an intended project change. Scoped document verification
is reported with the handoff; no application, parser, network-account, local
installation or database tests have been run. No universal completeness proof,
dependency installation, full transitive dependency/security audit or performance
benchmark is claimed. Remaining uncertainty is explicit rather than a blocker
to conservative manual-first tracking.
