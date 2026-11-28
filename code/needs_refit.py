"""Exit 0 if ratings.json is missing or older than this week's Monday 00:00 UTC (so the workflow refits), else 1."""
import os, sys, json, datetime as dt
root = os.environ.get("CS2_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(root, "data", "live", "cs04", "ratings.json")
now = dt.datetime.now(dt.timezone.utc)
monday = (now - dt.timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
sys.exit(0 if not os.path.exists(p) or json.load(open(p)).get("asof") != monday.isoformat() else 1)
