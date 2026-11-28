"""bo3.gg public API helpers (standard library only)."""
import json, re, time, urllib.request, urllib.parse, urllib.error

API = "https://api.bo3.gg/api/v1/"


def get(path, params=None, tries=5):
    url = API + path + ("?" + urllib.parse.urlencode(params, safe="[],") if params else "")
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cs04-paper"}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("bo3.gg request failed: " + url)


def _norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def norm_sim(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b: return 0
    if a == b: return 3
    if a in b or b in a: return 2
    return 1 if a[:4] == b[:4] else 0
