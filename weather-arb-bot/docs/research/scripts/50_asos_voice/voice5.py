"""Faithful voice transform: ASOS current temp = round_half_up(mean of last 5 one-minute values, need >=4),
then whole degC; reading written as the smallest whole degF consistent with that degC (mode=exact),
or with the original voice_transform formula (mode=orig), or the 5-min whole degF itself (mode=f5).
    python -I voice5.py IN OUT MODE"""
import csv, math, os, sys
from datetime import datetime, timedelta
src, dst, mode = sys.argv[1:4]
os.makedirs(dst, exist_ok=True)
rhu = lambda x: math.floor(x + 0.5)
for f in sorted(os.listdir(src)):
    if not f.endswith(".csv"):
        continue
    rows = list(csv.DictReader(open(os.path.join(src, f))))
    one = {}
    for r in rows:
        try:
            one[datetime.strptime(r["valid(UTC)"], "%Y-%m-%d %H:%M")] = float(r["tmpf"])
        except (ValueError, TypeError, KeyError):
            pass
    with open(os.path.join(dst, f), "w", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0].keys())); w.writeheader()
        for r in rows:
            try:
                t = datetime.strptime(r["valid(UTC)"], "%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                continue
            v = [one.get(t - timedelta(minutes=k)) for k in range(5)]
            v = [x for x in v if x is not None]
            if len(v) < 4:
                continue
            F5 = rhu(sum(v) / len(v))
            c = rhu((F5 - 32) * 5 / 9)
            lb = (c - 0.5) * 1.8 + 32
            if mode == "exact":
                x = math.ceil(lb)
            elif mode == "orig":
                x = lb - 0.5 + 0.001
            else:
                x = F5
            r["tmpf"] = f"{x:.3f}"
            w.writerow(r)
