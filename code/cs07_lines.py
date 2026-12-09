#!/usr/bin/env python3
"""CS07 Step 0 line logger (stdlib only).

Every run: pull the KashRock CS2 DFS props board, keep maps 1-2 KILLS and HEADSHOTS lines from every DFS book,
and append a row to the event log whenever a line is first seen or its line / price changes.
When a match starts, the last line seen before the start is written once to closing.csv (the line Step 0 tests).

  python code/cs07_lines.py run       # one snapshot (GitHub Actions calls this every 30 min)
  python code/cs07_lines.py summary   # counts so far

Needs env KASHROCK_KEY (GitHub secret) or secrets/kashrock_key.txt.
Raw data is never edited: events_YYYY-MM.csv and closing.csv are append-only.
"""
import csv, json, os, sys, time, datetime as dt, urllib.request, urllib.error

ROOT = os.path.expanduser(os.environ.get("CS2_ROOT", os.path.join(os.path.dirname(__file__), "..")))
OUT = os.path.join(ROOT, "data", "live", "cs07")
STATE = os.path.join(OUT, "state.json")
API = "https://kashrock.up.railway.app/v7/cs2/props"
STATS = ("CS2_KILLS_MAPS_1_2", "CS2_HEADSHOTS_MAPS_1_2")
# DFS books legal in Massachusetts (PrizePicks is the test book; the others are kept for comparison only)
BOOKS = {"prizepicks", "underdog", "betr", "dabble", "sleeper", "pick6", "draftkings", "fanduel"}
TOUCH_H = 6  # refresh last_seen at most every 6 h, so the state file only changes when lines change
UTC = dt.timezone.utc
FIELDS = ("seen_at", "event", "book", "kr_match_id", "start_time", "team", "opponent", "player_name", "player_id",
          "stat", "direction", "line", "odds", "payout_multiplier", "line_family", "is_alt_line", "odds_type",
          "is_promo", "fetched_at")
CLOSE_FIELDS = ("closed_at", "book", "kr_match_id", "start_time", "team", "opponent", "player_name", "player_id",
                "stat", "direction", "line", "odds", "payout_multiplier", "line_family", "is_alt_line", "odds_type",
                "is_promo", "first_seen", "last_seen", "n_changes")


def now():
    return dt.datetime.now(UTC)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def key():
    k = os.environ.get("KASHROCK_KEY", "").strip()
    if not k:
        p = os.path.join(ROOT, "secrets", "kashrock_key.txt")
        if os.path.exists(p):
            k = open(p).read().strip()
    if not k:
        sys.exit("KASHROCK_KEY is missing: add it under GitHub Settings -> Secrets and variables -> Actions.")
    return k


def get(url, k):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"X-API-Key": k, "User-Agent": "cs2-model/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(15 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < 3:
                time.sleep(15 * (attempt + 1))
                continue
            raise


def pull():
    """All DFS-board groups, paged."""
    k, groups, off = key(), [], 0
    for _ in range(20):
        b = get(API + "?view=rows&format=slim&limit=1000&offset=%d" % off, k)  # one page = one consistent board
        g = b.get("groups") or []
        groups += g
        if not b.get("has_more") or not g:
            break
        off += len(g)
        time.sleep(2)
    return groups


def rows_from(groups):
    out = []
    for g in groups:
        if g.get("stat_type") not in STATS:
            continue
        for d in g.get("dfs") or []:
            if d.get("line") is None or d.get("sportsbook_name") not in BOOKS:
                continue
            md = d.get("metadata") or {}
            promo = md.get("promo") or {}
            out.append({
                "book": d.get("sportsbook_name"), "kr_match_id": d.get("kr_match_id") or g.get("event_id"),
                "start_time": d.get("start_time") or d.get("event_time"), "team": d.get("team"),
                "opponent": d.get("opponent"), "player_name": d.get("player_name"),
                "player_id": d.get("canonical_player_id") or d.get("player_id"), "stat": g.get("stat_type"),
                "direction": d.get("direction"), "line": d.get("line"), "odds": d.get("odds"),
                "payout_multiplier": None if d.get("payout_multiplier") is None else round(float(d["payout_multiplier"]), 3), "line_family": d.get("line_family"),
                "is_alt_line": d.get("is_alt_line"), "odds_type": md.get("odds_type") or d.get("line_type"),
                "is_promo": promo.get("is_promo"), "fetched_at": d.get("fetched_at")})
    return out


def rkey(r):
    return "|".join(str(r[x]) for x in ("book", "kr_match_id", "player_id", "stat", "direction", "line_family",
                                         "is_alt_line"))


def sig(r):
    return [r["line"], r["odds"], r["payout_multiplier"], r["odds_type"], r["is_promo"], r["start_time"]]


def append(path, fields, rows):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)


def run():
    os.makedirs(OUT, exist_ok=True)
    t = now()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"open": {}, "runs": 0}
    rows = rows_from(pull())
    events, seen = [], set()
    for r in rows:
        k = rkey(r)
        if k in seen:
            continue
        seen.add(k)
        st = state["open"].get(k)
        if r["start_time"] and ts(r["start_time"]) <= t:
            continue  # seen at/after the scheduled start: never a pregame line (the close below keeps the last pregame value)
        if st is None:
            ev = "new"
        elif sig(r) != st["sig"]:
            ev = "change"
        else:
            if ts(st["last_seen"]) < t - dt.timedelta(hours=TOUCH_H):
                st["last_seen"] = iso(t)
            continue
        events.append(dict(r, seen_at=iso(t), event=ev))
        st = st or {"first_seen": iso(t), "n_changes": -1}
        st.update(row=r, sig=sig(r), last_seen=iso(t), n_changes=st["n_changes"] + 1)
        state["open"][k] = st

    # close every line whose match has started: last pregame value is the closing line
    closes = []
    for k, st in list(state["open"].items()):
        r = st["row"]
        started = r["start_time"] and ts(r["start_time"]) <= t
        stale = ts(st["last_seen"]) < t - dt.timedelta(days=3)  # vanished & long gone (rescheduled or pulled)
        if started or stale:
            closes.append(dict(r, closed_at=iso(t), first_seen=st["first_seen"], last_seen=st["last_seen"],
                               n_changes=st["n_changes"]))
            del state["open"][k]

    if events:
        append(os.path.join(OUT, "events_%s.csv" % t.strftime("%Y-%m")), FIELDS, events)
    if closes:
        append(os.path.join(OUT, "closing.csv"), CLOSE_FIELDS, closes)
    state.pop("runs", None)
    state.pop("last_run", None)
    json.dump(state, open(STATE + ".tmp", "w"), separators=(",", ":"), sort_keys=True)
    os.replace(STATE + ".tmp", STATE)
    pp = [r for r in rows if r["book"] == "prizepicks"]
    msg = "%s cs07: %d rows on board (%d PrizePicks: %d kills / %d HS), %d events, %d closed, %d open" % (
        iso(t), len(rows), len(pp), sum(r["stat"] == STATS[0] for r in pp), sum(r["stat"] == STATS[1] for r in pp),
        len(events), len(closes), len(state["open"]))
    print(msg)
    if events or closes:  # log only when something changed (keeps commits to real changes)
        os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
        open(os.path.join(ROOT, "logs", "cs07.log"), "a").write(msg + "\n")


def summary():
    p = os.path.join(OUT, "closing.csv")
    if not os.path.exists(p):
        print("no closing lines yet")
        return
    rows = list(csv.DictReader(open(p)))
    pp = {}
    for r in rows:
        if r["book"] == "prizepicks" and r["direction"] == "over" and r["line_family"] in ("main", ""):
            pp.setdefault((r["kr_match_id"], r["player_id"]), {})[r["stat"]] = r
    both = [v for v in pp.values() if len(v) == 2]
    print("closing rows: %d | PrizePicks players with both kills and HS closing lines: %d across %d matches" % (
        len(rows), len(both), len({v[STATS[0]]["kr_match_id"] for v in both})))


if __name__ == "__main__":
    {"run": run, "summary": summary}[(sys.argv[1:] or ["run"])[0]]()
