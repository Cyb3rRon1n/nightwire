"""How many players the Nightwire game has open; the studio holds GPU work while this is above 0."""
import json, sys, urllib.error, urllib.request

LIVE = "http://192.168.10.41:8000/api/live"


def players(url: str = LIVE, timeout: float = 5) -> int:
    """Open game connections. Refused = game server off = 0; a timeout or any other failure counts as someone playing (1)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return int(json.load(r)["players"])
    except urllib.error.URLError as e:
        return 0 if isinstance(e.reason, ConnectionRefusedError) else 1
    except Exception:
        return 1


if __name__ == "__main__":
    print(players())
    sys.exit(0)
