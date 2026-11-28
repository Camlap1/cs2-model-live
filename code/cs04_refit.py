"""CS04 weekly refit (Mondays 00:00 UTC): update bo3.gg data and refit the frozen CS03 M2 model.
Writes data/live/cs04/ratings.json. Needs numpy + scipy (installed by the workflow).
Model and roster rule are copied from hypotheses/CS03_power_rating/test.py (locked 2026-11-27); settings frozen.
"""
import os, sys, json, gzip, time, re, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy.optimize import minimize, minimize_scalar

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
from bo3 import get, norm_sim

ROOT = os.environ.get("CS2_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, "data", "live", "cs04"); CACHE = os.path.join(LIVE, "cache")
os.makedirs(CACHE, exist_ok=True)
START = "2025-09-01"                      # CS03 history start
HL, ONLINE, LAM2, WIN_DAYS = 75.0, 0.8, 1.0, 120
MAPS = {"de_mirage": "Mirage", "de_inferno": "Inferno", "de_nuke": "Nuke", "de_ancient": "Ancient", "de_anubis": "Anubis",
        "de_dust2": "Dust2", "de_train": "Train", "de_overpass": "Overpass", "de_vertigo": "Vertigo", "de_cache": "Cache"}


def load(name, default):
    p = os.path.join(CACHE, name + ".json.gz")
    return json.load(gzip.open(p, "rt")) if os.path.exists(p) else default


def save(name, obj):
    p = os.path.join(CACHE, name + ".json.gz")
    with gzip.open(p + ".tmp", "wt") as f: json.dump(obj, f, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def update_data(now):
    allm = load("all_matches", {})
    stop = (max((m["start_date"] for m in allm.values()), default=START + "T") [:10])
    stop = min(stop, (dt.datetime.fromisoformat(stop) - dt.timedelta(days=5)).strftime("%Y-%m-%d")) if allm else START
    off, new = 0, 0
    while True:
        r = get("matches", {"sort": "-start_date", "filter[matches.status][in]": "finished",
                            "filter[matches.discipline_id][eq]": 1, "page[limit]": 100, "page[offset]": off})
        res = r["results"]
        for m in res:
            if START <= m["start_date"][:10]:
                k = str(m["id"])
                if k not in allm: new += 1
                allm[k] = {x: m[x] for x in ("id", "slug", "team1_id", "team2_id", "team1_score", "team2_score",
                                             "winner_team_id", "bo_type", "start_date", "tournament_id", "tier")}
        if not res or res[-1]["start_date"][:10] < stop: break
        off += 100; time.sleep(0.1)
    save("all_matches", allm)
    # universe (as CS03): core = tier S/A participants since START; + teams with 5+ matches vs core
    core = {t for m in allm.values() if m["tier"] in ("s", "a") for t in (m["team1_id"], m["team2_id"]) if t}
    vs = {}
    for m in allm.values():
        for t, o in ((m["team1_id"], m["team2_id"]), (m["team2_id"], m["team1_id"])):
            if o in core and t not in core: vs[t] = vs.get(t, 0) + 1
    uni = core | {t for t, c in vs.items() if c >= 5}
    sel = {k: m for k, m in allm.items() if m["team1_id"] in uni and m["team2_id"] in uni}
    games = load("games", {})
    todo = [k for k in sel if k not in games]
    def fg(k):
        r = get("games", {"page[limit]": 10, "filter[games.match_id][eq]": k})
        return k, [{x: g[x] for x in ("id", "number", "map_name", "status", "winner_clan_score", "loser_clan_score",
                                       "winner_clan_name", "loser_clan_name")} for g in (r or {}).get("results", [])]
    with ThreadPoolExecutor(6) as ex:
        for k, v in ex.map(fg, todo): games[k] = v
    save("games", games)
    teams, tours = load("teams", {}), load("tours", {})
    ids = sorted({t for m in sel.values() for t in (m["team1_id"], m["team2_id"]) if str(t) not in teams})
    for i in range(0, len(ids), 50):
        for t in get("teams", {"page[limit]": 50, "filter[teams.id][in]": ",".join(map(str, ids[i:i + 50]))})["results"]:
            teams[str(t["id"])] = t["name"]
    tids = sorted({m["tournament_id"] for m in sel.values() if str(m["tournament_id"]) not in tours})
    for i in range(0, len(tids), 50):
        for t in get("tournaments", {"page[limit]": 50, "filter[tournaments.id][in]": ",".join(map(str, tids[i:i + 50]))})["results"]:
            tours[str(t["id"])] = {"name": t["name"], "type": t["event_type"], "tier": t["tier"]}
    save("teams", teams); save("tours", tours)
    lin = load("lineups", {})
    gids = [str(g["id"]) for k in sel for g in games.get(k, []) if g["status"] == "finished" and str(g["id"]) not in lin]
    def fl(g):
        r = get(f"games/{g}/players_stats")
        return g, [[p.get("steam_profile_id"), p.get("win")] for p in (r or [])]
    with ThreadPoolExecutor(8) as ex:
        for g, v in ex.map(fl, gids): lin[g] = v
    save("lineups", lin)
    print(f"data: {len(allm)} matches cached (+{new}); universe {len(uni)} teams; {len(sel)} kept; "
          f"+{len(todo)} game lists; +{len(gids)} lineups", flush=True)
    return sel, games, lin, teams, tours


def build_maps(sel, games, lin, teams, tours):
    rows = []
    for k, m in sorted(sel.items(), key=lambda kv: kv[1]["start_date"]):
        n1, n2 = teams.get(str(m["team1_id"]), ""), teams.get(str(m["team2_id"]), "")
        gs = sorted([g for g in games.get(k, []) if g["status"] == "finished" and g["winner_clan_score"] is not None
                     and g["loser_clan_score"] is not None and g["winner_clan_score"] + g["loser_clan_score"] > 0],
                    key=lambda g: g["number"])
        res, w1, w2, bad = [], 0, 0, False
        for g in gs:
            s = (norm_sim(g["winner_clan_name"], n1) - norm_sim(g["winner_clan_name"], n2)) + \
                (norm_sim(g["loser_clan_name"], n2) - norm_sim(g["loser_clan_name"], n1))
            if s == 0: bad = True; break
            t1 = s > 0; w1 += t1; w2 += (not t1)
            a, b = (g["winner_clan_score"], g["loser_clan_score"]) if t1 else (g["loser_clan_score"], g["winner_clan_score"])
            pl = lin.get(str(g["id"]), [])
            wi = sorted(str(p[0]) for p in pl if p[1] == 1); lo = sorted(str(p[0]) for p in pl if p[1] == 0)
            la, lb = (wi, lo) if t1 else (lo, wi)
            res.append((a, b, la, lb))
        if bad or (w1, w2) != (m["team1_score"], m["team2_score"]): continue
        t = tours.get(str(m["tournament_id"]), {})
        for a, b, la, lb in res:
            hi, low = max(a, b), min(a, b)
            if not ((hi == 13 and low <= 11) or (hi >= 16 and 1 <= hi - low <= 4 and a + b >= 28)): continue
            rows.append((m["start_date"], m["team1_id"], m["team2_id"], a, b, 1 if t.get("type") == "lan" else 0,
                         set(la) if len(la) == 5 else None, set(lb) if len(lb) == 5 else None))
    rows.sort(key=lambda r: r[0])
    return rows


def identities(rows):
    """CS03 roster rule incl. the 2026-11-27 fix (returning lineups rejoin their old identity)."""
    idents, cur_i, n_new, out = {}, {}, {}, []
    for r in rows:
        pair = []
        for tid, cur in ((r[1], r[6]), (r[2], r[7])):
            if tid not in idents: idents[tid] = [[f"{tid}#0", None]]; cur_i[tid] = 0; n_new[tid] = 0
            if cur is not None:
                lst, c = idents[tid], cur_i[tid]
                if not (lst[c][1] is None or len(cur & lst[c][1]) >= 3):
                    prev = [j for j, (_, lu) in enumerate(lst) if j != c and lu is not None and len(cur & lu) >= 3]
                    if prev: cur_i[tid] = max(prev, key=lambda j: len(cur & lst[j][1]))
                    else: n_new[tid] += 1; lst.append([f"{tid}#{n_new[tid]}", None]); cur_i[tid] = len(lst) - 1
                idents[tid][cur_i[tid]][1] = cur
            pair.append(idents[tid][cur_i[tid]][0])
        out.append(pair)
    current = {str(tid): idents[tid][cur_i[tid]][0] for tid in idents}
    return out, current


def fit(rows, ids_pairs, asof):
    keep = [i for i, r in enumerate(rows) if dt.datetime.fromisoformat(r[0].replace("Z", "+00:00")) < asof]
    names = sorted({n for i in keep for n in ids_pairs[i]}); idx = {n: j for j, n in enumerate(names)}; N = len(names)
    t = np.array([(asof - dt.datetime.fromisoformat(rows[i][0].replace("Z", "+00:00"))).total_seconds() / 86400 for i in keep])
    a = np.array([idx[ids_pairs[i][0]] for i in keep]); b = np.array([idx[ids_pairs[i][1]] for i in keep])
    ra = np.array([rows[i][3] for i in keep], float); rb = np.array([rows[i][4] for i in keep], float)
    lan = np.array([rows[i][5] for i in keep]); played = ra + rb
    s = (ra + 0.5) / (played + 1); y = np.log(s / (1 - s)); won = (ra > rb).astype(float)
    w = 0.5 ** (t / HL) * np.where(lan == 1, 1.0, ONLINE) * played / 24
    def f(r):
        e = y - (r[a] - r[b]); o = -np.sum(w * e * e) - LAM2 * np.sum(r * r)
        g = np.zeros(N); res = 2 * w * e; np.add.at(g, a, res); np.add.at(g, b, -res); g -= 2 * LAM2 * r
        return -o, -g
    r = minimize(f, np.zeros(N), jac=True, method="L-BFGS-B").x
    rec = t <= WIN_DAYS
    diff, yy = r[a[rec]] - r[b[rec]], won[rec]
    def nll(k):
        p = np.clip(1 / (1 + np.exp(-k * diff)), 1e-12, 1 - 1e-12)
        return -np.mean(yy * np.log(p) + (1 - yy) * np.log(1 - p))
    k = minimize_scalar(nll, bounds=(0.01, 50), method="bounded").x
    n120 = {}
    for j in np.concatenate([a[rec], b[rec]]): n120[names[j]] = n120.get(names[j], 0) + 1
    return {n: float(r[idx[n]]) for n in names}, float(k), n120, len(keep)


if __name__ == "__main__":
    now = dt.datetime.now(dt.timezone.utc)
    monday = (now - dt.timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    path = os.path.join(LIVE, "ratings.json")
    if "--if-stale" in sys.argv and os.path.exists(path):
        if json.load(open(path)).get("asof") == monday.isoformat():
            print("ratings already fit for", monday.isoformat()); sys.exit(0)
    sel, games, lin, teams, tours = update_data(now)
    rows = build_maps(sel, games, lin, teams, tours)
    pairs, current = identities(rows)
    rating, k, n120, nfit = fit(rows, pairs, monday)
    json.dump({"asof": monday.isoformat(), "fit_at": now.isoformat(timespec="seconds"), "k": k, "maps_in_fit": nfit,
               "rating": rating, "n120": n120, "current_identity": current, "team_names": teams},
              open(path, "w"), separators=(",", ":"))
    print(f"refit as of {monday.isoformat()}: {nfit} maps, {len(rating)} identities, k = {k:.3f}")
