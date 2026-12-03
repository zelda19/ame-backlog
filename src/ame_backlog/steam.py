"""User-triggered Steam requests and conservative response validation."""

import json
import re
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ENDPOINT = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
LIMIT = 8 * 1024 * 1024
MAX_GAMES = 50_000
STEAM_BASE = 76561197960265728
APPID_MAX = 2**32 - 1


def account_id(value):
    return (isinstance(value, str) and re.fullmatch(r"[0-9]{17}", value) is not None
            and STEAM_BASE < int(value) <= STEAM_BASE + APPID_MAX)


def app_id(value):
    return type(value) is int and 1 <= value <= APPID_MAX


def minutes(value):
    return type(value) is int and 0 <= value <= 2**32 - 1


class SyncError(ValueError):
    """A fixed, user-safe sync outcome."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def https_get(request):
    # Never use environment proxies, redirects or urllib's shared opener.
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=10) as response:
        return response.status, response.read(LIMIT + 1)


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


@dataclass(frozen=True)
class OwnedGame:
    appid: int
    title: str
    minutes: int | None


def fetch_owned(identity: str, anchor: int, key: str, transport=https_get) -> tuple[OwnedGame, ...]:
    if not account_id(identity) or not app_id(anchor):
        raise SyncError("Enter your SteamID64 and the app ID of a game you know you own.")
    if re.fullmatch(r"[a-fA-F0-9]{32}", key) is None:
        raise SyncError("Enter a 32-character hexadecimal Steam Web API key.")
    query = urlencode({"input_json": json.dumps({
        "steamid": identity, "include_appinfo": True, "include_played_free_games": True,
    })})
    request = Request(ENDPOINT + "?" + query, headers={"Accept": "application/json"})
    request.add_unredirected_header("x-webapi-key", key)
    try:
        status, raw = transport(request)
    except HTTPError as error:
        status, raw = error.code, b""
        error.close()
    except Exception:
        # Transport exceptions can contain URLs, headers or other private data.
        raise SyncError("Steam could not be reached securely. No changes made.") from None
    if status in (401, 403):
        raise SyncError("Steam denied access. Check the owner key and game visibility; no changes made.")
    if status in (429, 503):
        raise SyncError("Steam is busy or limiting requests. Try manually later; no changes made.")
    if status != 200:
        raise SyncError("Steam returned an unexpected HTTP status. No changes made.")
    try:
        if not isinstance(raw, bytes) or len(raw) > LIMIT:
            raise ValueError
        envelope = json.loads(raw, object_pairs_hook=unique_object)
        response = envelope["response"]
        for scope in (envelope, response):
            if "steamid" in scope:
                reported = scope["steamid"]
                if type(reported) not in (int, str) or str(reported) != identity:
                    raise SyncError("Steam returned a different account ID. No changes made.")
        rows, count = response["games"], response["game_count"]
        if (not isinstance(rows, list) or type(count) is not int or count != len(rows)
                or not 1 <= count <= MAX_GAMES):
            raise ValueError
        seen, games = set(), []
        for row in rows:
            appid, name = row["appid"], row["name"]
            played = row.get("playtime_forever")
            if (not app_id(appid) or appid in seen or not isinstance(name, str)
                    or not name.strip() or len(name) > 512 or not name.isprintable()
                    or key.lower() in name.lower()
                    or (played is not None and not minutes(played))):
                raise ValueError
            seen.add(appid)
            games.append(OwnedGame(appid, name.strip(), played))
    except SyncError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise SyncError("Steam returned empty, incomplete or invalid data. No changes made.") from None
    if anchor not in seen:
        raise SyncError("The known owned game was not returned. Verify the account and visibility; no changes made.")
    return tuple(games)
