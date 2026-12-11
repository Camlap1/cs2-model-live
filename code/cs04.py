"""CS04 paper trade (pre-registered 2026-11-28; hypotheses/CS04_paper_ev/preregistration.md). Standard library only.

  python code/cs04.py run     # every run: snapshot Thunderpick prices, decide series that have started, grade, dashboard
  python code/cs04.py clv     # weekly: Pinnacle closing line value via OddsPapi (free historical odds; ~1 quota call/9 days)
  python code/cs04.py dash    # rebuild dashboard files only
  python code/cs04.py check   # print what the next run would see (no writes)
  python code/cs04.py test-alert   # send a test phone alert (needs NTFY_TOPIC)
Phone alerts (ntfy, optional): a lean alert 30-90 min before each eligible series whose current price clears the EV bar,
a bet alert when a paper bet is logged, and a result alert when it is graded. Silent 11 PM-7 AM ET. Alerts never
change the paper trade.

Rule (frozen): EV = P(side) x Thunderpick odds; bet the higher-EV side if EV > 1.05; flat 1 unit; price = last snapshot
before the scheduled start, and only if that snapshot is within 3 hours of the start. Tier S/A, Bo1/3/5, both teams with
>= 15 rated maps in the previous 120 days. Series scheduled on/after 2026-11-29 00:00 UTC.
"""
import os, sys, csv, json, math, random, datetime as dt, urllib.request, urllib.parse, urllib.error, re, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
from bo3 import get

ROOT = os.environ.get("CS2_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, "data", "live", "cs04"); DASH = os.path.join(LIVE, "dash")
os.makedirs(DASH, exist_ok=True)
SNAP, DEC = os.path.join(LIVE, "snapshots.csv"), os.path.join(LIVE, "decisions.csv")
UTC = dt.timezone.utc
FIRST = dt.datetime(2026, 11, 29, tzinfo=UTC)
EV_MIN, MIN_MAPS, MAX_STALE_H = 1.05, 15, 3.0
SNAP_F = ["ts_utc", "match_id", "slug", "start_utc", "tier", "bo", "team1_id", "team2_id", "provider", "odds1", "odds2"]
DEC_F = ["match_id", "slug", "start_utc", "tier", "bo", "team1_id", "team2_id", "team1", "team2", "snap_ts", "odds1", "odds2",
         "ratings_asof", "r1", "r2", "k", "q_map1", "p1", "ev1", "ev2", "eligible", "reason", "bet_side", "bet_team",
         "bet_odds", "status", "winner", "result", "units", "graded_at", "close_p_bet", "close_fixture", "clv"]


def now(): return dt.datetime.now(UTC)


# ---------- phone alerts (ntfy; NTFY_TOPIC secret). Alerts never change the paper trade. ----------
ALERTS = os.path.join(LIVE, "alerts.json")
try:
    from zoneinfo import ZoneInfo; ET = ZoneInfo("America/New_York")
except Exception: ET = UTC


def notify(title, msg, quiet=False):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic: print(f"[alert] {title}: {msg}"); return
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode(), method="POST",
                                     headers={"Title": title, "Priority": "min" if quiet else "default", "Tags": "video_game"})
        urllib.request.urlopen(req, timeout=15).read()
    except Exception as e:
        print("alert failed:", e)


def et_str(t): return t.astimezone(ET).strftime("%a %-I:%M %p ET")
def quiet_hours(t): h = t.astimezone(ET).hour; return h >= 23 or h < 7    # silent (no sound) 11 PM-7 AM ET
def ts(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
def read(p): return list(csv.DictReader(open(p))) if os.path.exists(p) else []
def write(p, rows, f):
    with open(p + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=f); w.writeheader(); w.writerows(rows)
    os.replace(p + ".tmp", p)


def ratings():
    p = os.path.join(LIVE, "ratings.json")
    return json.load(open(p)) if os.path.exists(p) else None


def series_p(q, bo):
    if bo == 1: return q
    if bo == 3: return q * q * (3 - 2 * q)
    if bo == 5: r = 1 - q; return q ** 3 * (1 + 3 * r + 6 * r * r)
    return None


# ---------- 1. snapshot ----------
def snapshot(t_now, dry=False):
    r = get("matches", {"sort": "start_date", "filter[matches.status][in]": "upcoming", "filter[matches.discipline_id][eq]": 1,
                        "filter[matches.tier][in]": "s,a", "page[limit]": 100})
    rows = []
    for m in r["results"]:
        st = ts(m["start_date"])
        if st < FIRST or st > t_now + dt.timedelta(hours=26): continue
        bu = m.get("bet_updates") or {}
        o1, o2 = (bu.get("team_1") or {}).get("coeff"), (bu.get("team_2") or {}).get("coeff")
        # make sure team_1/team_2 of the odds are the match's team1/team2
        if (bu.get("team_1") or {}).get("team_id") not in (None, m["team1_id"]):
            o1, o2 = o2, o1
        rows.append({"ts_utc": t_now.isoformat(timespec="seconds"), "match_id": m["id"], "slug": m["slug"],
                     "start_utc": m["start_date"], "tier": m["tier"], "bo": m["bo_type"], "team1_id": m["team1_id"],
                     "team2_id": m["team2_id"], "provider": bu.get("provider") or "", "odds1": o1 or "", "odds2": o2 or ""})
    if not dry:
        old = read(SNAP); write(SNAP, old + rows, SNAP_F)
    return rows


# ---------- 2. decide ----------
def decide(t_now, R):
    snaps, decs = read(SNAP), read(DEC)
    done = {d["match_id"] for d in decs}
    by = {}
    for s in snaps: by.setdefault(s["match_id"], []).append(s)
    names = (R or {}).get("team_names", {})
    new = []
    for mid, ss in by.items():
        if mid in done: continue
        start = ts(max(ss, key=lambda s: s["ts_utc"])["start_utc"])      # latest known scheduled start
        if start > t_now: continue
        pre = [s for s in ss if ts(s["ts_utc"]) < start]
        last = max(pre, key=lambda s: s["ts_utc"]) if pre else max(ss, key=lambda s: s["ts_utc"])
        d = {k: "" for k in DEC_F}
        d.update({"match_id": mid, "slug": last["slug"], "start_utc": start.isoformat(), "tier": last["tier"], "bo": last["bo"],
                  "team1_id": last["team1_id"], "team2_id": last["team2_id"],
                  "team1": names.get(last["team1_id"], last["team1_id"]), "team2": names.get(last["team2_id"], last["team2_id"]),
                  "snap_ts": last["ts_utc"] if pre else "", "odds1": last["odds1"] if pre else "", "odds2": last["odds2"] if pre else "",
                  "eligible": 0})
        reason = ""
        if not pre: reason = "no snapshot before start"
        elif (start - ts(last["ts_utc"])).total_seconds() / 3600 > MAX_STALE_H: reason = "last snapshot > 3h before start"
        elif last["provider"] != "thunderpick" or not last["odds1"] or not last["odds2"]: reason = "no Thunderpick price"
        elif int(last["bo"]) not in (1, 3, 5): reason = f"Bo{last['bo']}"
        elif last["tier"] not in ("s", "a"): reason = "tier"
        elif not R or ts(R["asof"]) > start: reason = "no ratings fit before start"
        if not reason:
            cur = R["current_identity"]; i1, i2 = cur.get(last["team1_id"]), cur.get(last["team2_id"])
            if i1 not in R["rating"] or i2 not in R["rating"]: reason = "team not rated"
            elif R["n120"].get(i1, 0) < MIN_MAPS or R["n120"].get(i2, 0) < MIN_MAPS: reason = "fewer than 15 rated maps in 120 days"
        if not reason:
            r1, r2, k = R["rating"][i1], R["rating"][i2], R["k"]
            q = 1 / (1 + math.exp(-k * (r1 - r2))); p1 = series_p(q, int(last["bo"]))
            o1, o2 = float(last["odds1"]), float(last["odds2"]); ev1, ev2 = p1 * o1, (1 - p1) * o2
            d.update({"ratings_asof": R["asof"], "r1": round(r1, 4), "r2": round(r2, 4), "k": round(k, 4), "q_map1": round(q, 4),
                      "p1": round(p1, 4), "ev1": round(ev1, 4), "ev2": round(ev2, 4), "eligible": 1})
            if max(ev1, ev2) > EV_MIN:
                side = 1 if ev1 >= ev2 else 2
                d.update({"bet_side": side, "bet_team": d["team1"] if side == 1 else d["team2"], "bet_odds": o1 if side == 1 else o2})
            else: reason = "EV <= 1.05 both sides"
        d["reason"] = reason
        new.append(d)
    if new: write(DEC, decs + new, DEC_F)
    return new


# ---------- 3. grade ----------
def grade(t_now):
    decs = read(DEC)
    todo = [d for d in decs if d["eligible"] == "1" and not d["result"] and ts(d["start_utc"]) < t_now - dt.timedelta(hours=1)]
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        res = get("matches", {"filter[matches.id][in]": ",".join(d["match_id"] for d in chunk), "page[limit]": 50})["results"]
        ms = {str(m["id"]): m for m in res}
        for d in chunk:
            m = ms.get(d["match_id"])
            if not m: continue
            st = m["status"]
            if st in ("upcoming", "current"): continue
            d["status"] = st; d["graded_at"] = t_now.isoformat(timespec="seconds")
            played = (m.get("team1_score") or 0) + (m.get("team2_score") or 0)
            if st != "finished" or played == 0 or not m.get("winner_team_id"):
                d["result"] = "void"; d["units"] = 0 if d["bet_side"] else ""; continue
            games = (get("games", {"filter[games.match_id][eq]": d["match_id"], "page[limit]": 10}) or {}).get("results", [])
            if not any((g.get("winner_clan_score") or 0) + (g.get("loser_clan_score") or 0) > 0 for g in games):
                d["result"] = "void"; d["units"] = 0 if d["bet_side"] else ""; continue      # forfeit / walkover
            win_side = 1 if str(m["winner_team_id"]) == d["team1_id"] else 2
            d["winner"] = win_side
            if d["bet_side"]:
                won = int(d["bet_side"]) == win_side
                d["result"] = "W" if won else "L"; d["units"] = round(float(d["bet_odds"]) - 1, 4) if won else -1
            else:
                d["result"] = "no bet"
    write(DEC, decs, DEC_F)


# ---------- 4. CLV vs Pinnacle (secondary) ----------
def clv(t_now):
    key = os.environ.get("ODDSPAPI_KEY", "").strip()
    if not key: print("no ODDSPAPI_KEY; skipping CLV"); return
    decs = read(DEC)
    todo = [d for d in decs if d["bet_side"] and d["result"] in ("W", "L") and not d["close_fixture"]
            and ts(d["start_utc"]) < t_now - dt.timedelta(hours=12)]
    if not todo: print("CLV: nothing to do"); return
    reqp = os.path.join(LIVE, "oddspapi_requests.json")
    used = json.load(open(reqp)) if os.path.exists(reqp) else {}
    month = t_now.strftime("%Y-%m")
    def call(path, **p):
        p["apiKey"] = key
        url = "https://api.oddspapi.io/v4/" + path + "?" + urllib.parse.urlencode(p)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cs04"}), timeout=60) as r:
                    return json.loads(r.read().decode() or "null")
            except urllib.error.HTTPError as e:
                if e.code == 429: time.sleep(10 * (attempt + 1)); continue
                return None
            except Exception: time.sleep(5)
        return None
    starts = sorted(ts(d["start_utc"]) for d in todo)
    fx, t0 = [], starts[0] - dt.timedelta(days=1)
    while t0 < starts[-1] + dt.timedelta(days=1):
        t1 = min(t0 + dt.timedelta(days=9), starts[-1] + dt.timedelta(days=1))
        if used.get(month, 0) >= 15: print("CS04 OddsPapi budget (15/month) reached; CLV paused"); break
        res = call("fixtures", sportId=17, **{"from": t0.strftime("%Y-%m-%dT%H:%M:%SZ"), "to": t1.strftime("%Y-%m-%dT%H:%M:%SZ")})
        used[month] = used.get(month, 0) + 1
        fx += res or []; t0 = t1; time.sleep(1.5)
    json.dump(used, open(reqp, "w"))
    nk = lambda s: re.sub(r"(team|esports|esport|gaming|clan)", "", re.sub(r"[^a-z0-9]", "", (s or "").lower()))
    for d in todo:
        st = ts(d["start_utc"]); a, b = nk(d["team1"]), nk(d["team2"])
        cand = [f for f in fx if abs((ts(f["startTime"]) - st).total_seconds()) <= 86400 and
                {nk(f["participant1Name"]), nk(f["participant2Name"])} == {a, b}]
        if not cand: d["close_fixture"] = "unmatched"; continue
        f = min(cand, key=lambda f: abs((ts(f["startTime"]) - st).total_seconds()))
        h = call("historical-odds", fixtureId=f["fixtureId"], bookmakers="pinnacle"); time.sleep(5.5)
        try: oc = h["bookmakers"]["pinnacle"]["markets"]["171"]["outcomes"]
        except (TypeError, KeyError): d["close_fixture"] = f["fixtureId"] + " (no Pinnacle)"; continue
        fst = ts(f["startTime"]); px = {}
        for o in ("171", "172"):
            pre = [s for p in oc.get(o, {}).get("players", {}).values() for s in p if ts(s["createdAt"]) < fst and s.get("price")]
            if pre: px[o] = max(pre, key=lambda s: s["createdAt"])["price"]
        if len(px) < 2: d["close_fixture"] = f["fixtureId"] + " (no pre-start price)"; continue
        p_p1 = (1 / px["171"]) / (1 / px["171"] + 1 / px["172"])
        team1_is_p1 = nk(f["participant1Name"]) == a
        p_team1 = p_p1 if team1_is_p1 else 1 - p_p1
        p_bet = p_team1 if d["bet_side"] == "1" else 1 - p_team1
        d["close_fixture"] = f["fixtureId"]; d["close_p_bet"] = round(p_bet, 4)
        d["clv"] = round(p_bet - 1 / float(d["bet_odds"]), 4)
    write(DEC, decs, DEC_F)
    print(f"CLV: {sum(1 for d in todo if d['clv'] != '')} of {len(todo)} bets priced; OddsPapi calls this month {used.get(month, 0)}")


def lean_alerts(t_now, R):
    if not R: return
    sent = json.load(open(ALERTS)) if os.path.exists(ALERTS) else {}
    latest = {}
    for s_ in read(SNAP):
        if s_["match_id"] not in latest or s_["ts_utc"] > latest[s_["match_id"]]["ts_utc"]: latest[s_["match_id"]] = s_
    names = R.get("team_names", {})
    for mid, s_ in latest.items():
        st = ts(s_["start_utc"]); mins = (st - t_now).total_seconds() / 60
        if not (25 < mins <= 95) or f"lean:{mid}" in sent: continue
        if s_["provider"] != "thunderpick" or not s_["odds1"] or not s_["odds2"] or int(s_["bo"]) not in (1, 3, 5): continue
        cur = R["current_identity"]; i1, i2 = cur.get(s_["team1_id"]), cur.get(s_["team2_id"])
        if i1 not in R["rating"] or i2 not in R["rating"]: continue
        if R["n120"].get(i1, 0) < MIN_MAPS or R["n120"].get(i2, 0) < MIN_MAPS: continue
        q = 1 / (1 + math.exp(-R["k"] * (R["rating"][i1] - R["rating"][i2]))); p1 = series_p(q, int(s_["bo"]))
        o1, o2 = float(s_["odds1"]), float(s_["odds2"]); ev1, ev2 = p1 * o1, (1 - p1) * o2
        t1, t2 = names.get(s_["team1_id"], s_["team1_id"]), names.get(s_["team2_id"], s_["team2_id"])
        if max(ev1, ev2) <= EV_MIN: continue
        side, p, o, ev = (t1, p1, o1, ev1) if ev1 >= ev2 else (t2, 1 - p1, o2, ev2)
        notify(f"CS04 lean: {side} ({t1} vs {t2})",
               f"Bo{s_['bo']} {et_str(st)}. Model {p:.0%} for {side}; Thunderpick {o:.2f} (EV {ev:.2f}). "
               f"Worth it at {EV_MIN / p:.2f} or better. Paper bet is decided at the last price before the start.",
               quiet=quiet_hours(t_now))
        sent[f"lean:{mid}"] = t_now.isoformat(timespec="seconds")
    json.dump(sent, open(ALERTS, "w"))


def bet_alerts(new, t_now):
    for d in new:
        if not d["bet_side"]: continue
        notify(f"CS04 paper bet: {d['bet_team']} @ {float(d['bet_odds']):.2f}",
               f"{d['team1']} vs {d['team2']}, Bo{d['bo']}. Model {float(d['p1']) if d['bet_side'] == 1 else 1 - float(d['p1']):.0%}, "
               f"EV {max(float(d['ev1']), float(d['ev2'])):.2f}. Logged at the last price before the start.", quiet=quiet_hours(t_now))


def result_alerts(before, t_now):
    after = {d["match_id"]: d for d in read(DEC)}
    for mid, d in after.items():
        if d["bet_side"] and d["result"] in ("W", "L") and before.get(mid, {}).get("result") not in ("W", "L"):
            u = float(d["units"])
            notify(f"CS04 {'WIN' if d['result'] == 'W' else 'LOSS'}: {d['bet_team']} {u:+.2f}u",
                   f"{d['team1']} vs {d['team2']}. Bet {d['bet_team']} @ {float(d['bet_odds']):.2f}.", quiet=quiet_hours(t_now))


# ---------- Amendment 1 (locked 2026-12-11): closing-EV futility stop ----------
# Closing EV of a bet = Pinnacle de-vigged closing p of the side bet x Thunderpick odds taken - 1.
# Checkpoints at 50 bets with a close, then every 25 to 300. STOP (as FAIL) if the 95% bootstrap CI upper bound < 0.
# Each checkpoint uses the first N bets (by start time) so its verdict never changes later. Futility only.
CEV_CHECKPOINTS = list(range(50, 301, 25))

def _boot_ci(x, seed=2026, B=5000):
    rnd = random.Random(seed); n = len(x)
    bs = sorted(sum(rnd.choice(x) for _ in range(n)) / n for _ in range(B))
    return round(bs[int(0.025 * B) - 1], 4), round(bs[int(0.975 * B) - 1], 4)

def closing_ev(bets, t_now):
    rows = sorted((d for d in bets if d["close_p_bet"] not in ("", None)), key=lambda d: d["start_utc"])
    x = [float(d["close_p_bet"]) * float(d["bet_odds"]) - 1 for d in rows]
    out = {"n": len(x), "avg": round(sum(x) / len(x), 4) if x else None, "ci": [None, None], "stop": None,
           "next": next((c for c in CEV_CHECKPOINTS if c > len(x)), None)}
    if len(x) >= 10: out["ci"] = list(_boot_ci(x))
    sent = json.load(open(ALERTS)) if os.path.exists(ALERTS) else {}
    for cp in CEV_CHECKPOINTS:
        if len(x) < cp: break
        xs = x[:cp]; avg = sum(xs) / cp; lo, hi = _boot_ci(xs)
        stop = hi < 0
        if stop and out["stop"] is None: out["stop"] = cp
        key = f"cev:{cp}"
        if key not in sent:
            notify(f"CS04 checkpoint {cp} bets: {'STOP' if stop else 'CONTINUE'}",
                   f"Closing EV {avg:+.1%} (95% CI {lo:+.1%} to {hi:+.1%}). "
                   + ("Upper bound below 0: Amendment 1 says stop CS04 as FAIL. Confirm with Claude before switching off."
                      if stop else "Not confidently negative: CS04 continues."), quiet=quiet_hours(t_now))
            sent[key] = t_now.isoformat(timespec="seconds")
            json.dump(sent, open(ALERTS, "w"))
        if stop: break
    return out


# ---------- 5. dashboard files ----------
def dash(t_now, R):
    decs = read(DEC)
    bets = [d for d in decs if d["bet_side"]]
    graded = [d for d in bets if d["result"] in ("W", "L")]
    units = [float(d["units"]) for d in graded]
    n = len(units); roi = sum(units) / n if n else None
    ci = None
    if n >= 20:
        rnd = random.Random(2026); bs = sorted(sum(rnd.choice(units) for _ in range(n)) / n for _ in range(5000))
        ci = [round(bs[124], 4), round(bs[4874], 4)]
    clvs = [float(d["clv"]) for d in graded if d["clv"] != ""]
    cev = closing_ev(bets, t_now)
    status = "running"
    if cev["stop"]: status = f"STOP signalled at {cev['stop']} bets (Amendment 1 closing-EV futility) - awaiting Cameron's confirmation"
    if n >= 150 and roi is not None and roi <= -0.10: status = "FAIL (futility stop at 150 bets)"
    elif n >= 300: status = ("PASS" if ci and ci[0] > 0 else "FAIL" if roi <= 0 else "AMBIGUOUS -> continue to 600")
    summary = {"updated": t_now.isoformat(timespec="seconds"), "ratings_asof": (R or {}).get("asof"), "bets": len(bets),
               "graded": n, "wins": sum(1 for d in graded if d["result"] == "W"), "losses": sum(1 for d in graded if d["result"] == "L"),
               "pending": sum(1 for d in bets if not d["result"]), "voids": sum(1 for d in bets if d["result"] == "void"),
               "units": round(sum(units), 3), "roi": None if roi is None else round(roi, 4), "roi_ci95": ci,
               "avg_odds": round(sum(float(d["bet_odds"]) for d in graded) / n, 3) if n else None,
               "clv_n": len(clvs), "clv_avg": round(sum(clvs) / len(clvs), 4) if clvs else None,
               "cev_n": cev["n"], "cev_avg": cev["avg"], "cev_ci_low": cev["ci"][0], "cev_ci_high": cev["ci"][1],
               "cev_next_checkpoint": cev["next"],
               "series_seen": len(decs), "eligible": sum(1 for d in decs if d["eligible"] == "1"),
               "progress": f"{n}/300 bets", "status": status}
    row = dict(summary); row["roi_ci_low"], row["roi_ci_high"] = (ci or [None, None]); row.pop("roi_ci95")
    json.dump([row], open(os.path.join(DASH, "summary.json"), "w"), indent=1)   # one-row table for the dashboard
    cols = ["match_id", "start_utc", "tier", "bo", "team1", "team2", "odds1", "odds2", "p1", "ev1", "ev2", "bet_team", "bet_odds",
            "result", "units", "close_p_bet", "clv", "reason"]
    json.dump([{c: d[c] for c in cols} for d in sorted(decs, key=lambda d: d["start_utc"], reverse=True)],
              open(os.path.join(DASH, "decisions.json"), "w"))
    # upcoming: latest snapshot per undecided match with the model's current view
    snaps = read(SNAP); done = {d["match_id"] for d in decs}; latest = {}
    for s in snaps:
        if s["match_id"] not in done and (s["match_id"] not in latest or s["ts_utc"] > latest[s["match_id"]]["ts_utc"]):
            latest[s["match_id"]] = s
    up = []
    names = (R or {}).get("team_names", {})
    for s in sorted(latest.values(), key=lambda s: s["start_utc"]):
        if ts(s["start_utc"]) < t_now: continue
        row = {"match_id": s["match_id"], "start_utc": s["start_utc"], "tier": s["tier"], "bo": s["bo"], "team1": names.get(s["team1_id"], s["team1_id"]),
               "team2": names.get(s["team2_id"], s["team2_id"]), "odds1": s["odds1"], "odds2": s["odds2"], "p1": "", "lean": ""}
        if R:
            cur = R["current_identity"]; i1, i2 = cur.get(s["team1_id"]), cur.get(s["team2_id"])
            if i1 in R["rating"] and i2 in R["rating"] and s["odds1"] and s["odds2"] and int(s["bo"]) in (1, 3, 5):
                q = 1 / (1 + math.exp(-R["k"] * (R["rating"][i1] - R["rating"][i2]))); p1 = series_p(q, int(s["bo"]))
                ev1, ev2 = p1 * float(s["odds1"]), (1 - p1) * float(s["odds2"])
                ok = R["n120"].get(i1, 0) >= MIN_MAPS and R["n120"].get(i2, 0) >= MIN_MAPS
                row["p1"] = round(p1, 3)
                row["lean"] = ("" if not ok else (row["team1"] if ev1 >= ev2 else row["team2"]) + f" EV {max(ev1, ev2):.3f}"
                               if max(ev1, ev2) > EV_MIN else "no bet at current price")
        up.append(row)
    json.dump(up, open(os.path.join(DASH, "upcoming.json"), "w"))
    return summary


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    t, R = now(), ratings()
    if mode == "check":
        rows = snapshot(t, dry=True)
        print(f"ratings as of {(R or {}).get('asof')}; {len(rows)} tier S/A series in the next 26h with prices:")
        for r in rows[:15]: print(" ", r["start_utc"][:16], r["slug"][:50], r["provider"], r["odds1"], r["odds2"])
    elif mode == "run":
        rows = snapshot(t); new = decide(t, R)
        before = {d["match_id"]: d for d in read(DEC)}; grade(t); s = dash(t, R)
        lean_alerts(t, R); bet_alerts(new, t); result_alerts(before, t)
        nb = [d for d in new if d["bet_side"]]
        print(f"{t:%Y-%m-%d %H:%M} UTC: {len(rows)} snapshots, {len(new)} series decided ({len(nb)} paper bets); "
              f"record {s['wins']}-{s['losses']}, {s['units']:+.2f}u, {s['progress']}")
        for d in nb: print(f"  BET {d['bet_team']} @ {d['bet_odds']} ({d['team1']} vs {d['team2']}, Bo{d['bo']}, EV {max(float(d['ev1']), float(d['ev2'])):.3f})")
    elif mode == "clv":
        clv(t); dash(t, R)
    elif mode == "test-alert":
        notify("CS04 test alert", "Phone alerts are working. Leans arrive 30-90 min before eligible tier S/A series.")
    elif mode == "dash":
        print(json.dumps(dash(t, R), indent=1))
