"""Rewrite IEM one-minute ASOS files as what a whole-°C voice/radio reading would prove.

The ASOS voice (phone / radio) gives the temperature in whole °C. A reading c proves
T ≥ c − 0.5 °C, i.e. F ≥ (c − 0.5)·1.8 + 32. A bucket with top `hi` (whole °F) is dead
once F ≥ hi + 0.5. 34_ fires when its reading > hi + margin, so the rewritten value is
F_lb − 0.5 + 0.001: margin 0 = "the voice reading proves the bucket dead",
margin 1 = "proves it 1 °F beyond".
    python -I voice_transform.py <IN_DIR> <OUT_DIR>
"""
import csv, math, os, sys
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
for f in sorted(os.listdir(src)):
    if not f.endswith(".csv"):
        continue
    with open(os.path.join(src, f)) as fi, open(os.path.join(dst, f), "w", newline="") as fo:
        r, w = csv.DictReader(fi), None
        for row in r:
            if w is None:
                w = csv.DictWriter(fo, fieldnames=r.fieldnames); w.writeheader()
            try:
                F = float(row["tmpf"])
            except (ValueError, TypeError):
                continue
            c = math.floor((F - 32) * 5 / 9 + 0.5)
            row["tmpf"] = f"{(c - 0.5) * 1.8 + 32 - 0.5 + 0.001:.3f}"
            w.writerow(row)
