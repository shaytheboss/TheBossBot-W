"""Mr. Mispar's statistics toolkit — standard library only, no numpy needed.

    python weather-arb-bot/docs/team/mispar/stats_toolkit.py --selfcheck

checks every function against known textbook values. To use it in an analysis:

    import sys; sys.path.insert(0, "weather-arb-bot/docs/team/mispar")
    from stats_toolkit import *

Conventions: a "contract" pays 1 if it wins and 0 if not; `price` is what was
paid for it (the ask for YES, 1 − YES bid for NO), `q` the true win probability.
Per-share P&L is `won − price`.
"""
from __future__ import annotations

import math
import random
import sys
from statistics import NormalDist, fmean

_N = NormalDist()


# ── distributions ────────────────────────────────────────────────────────────

def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta (Numerical Recipes 6.4)."""
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        de = d * c
        h *= de
        if abs(de - 1) < 1e-12:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbt) * _betacf(a, b, x) / a
    return 1 - math.exp(lbt) * _betacf(b, a, 1 - x) / b


def t_sf(t: float, df: float) -> float:
    """One-sided P(T > t) for Student's t with df degrees of freedom."""
    p = 0.5 * betainc(df / 2, 0.5, df / (df + t * t))
    return p if t > 0 else 1 - p


def t_pvalue(t: float, df: float, two_sided: bool = True) -> float:
    return 2 * t_sf(abs(t), df) if two_sided else t_sf(t, df)


def binom_sf(k: int, n: int, p: float) -> float:
    """Exact P(X >= k), X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return betainc(k, n - k + 1, p)


# ── win rates ────────────────────────────────────────────────────────────────

def wilson_ci(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    """Wilson score interval for a win rate k/n — the default for rates."""
    if n == 0:
        return (0.0, 1.0)
    z = _N.inv_cdf(0.5 + conf / 2)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def clopper_pearson(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    """Exact (conservative) interval — use for small n or rates near 0/1."""
    a = (1 - conf) / 2

    def solve(target, kk, nn):
        lo, hi = 0.0, 1.0
        for _ in range(100):
            mid = (lo + hi) / 2
            if betainc(kk, nn, mid) < target:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else solve(a, k, n - k + 1)
    upper = 1.0 if k == n else solve(1 - a, k + 1, n - k)
    return (lower, upper)


def beats_price(k: int, n: int, avg_price: float) -> dict:
    """Did k wins in n bets at an average price beat that price? One-sided exact test."""
    return {"win_rate": k / n, "break_even": avg_price, "ci95": wilson_ci(k, n),
            "p_value": binom_sf(k, n, avg_price), "ev_per_share": k / n - avg_price}


# ── P&L with clustered observations ──────────────────────────────────────────

def clustered_mean(values, clusters) -> dict:
    """Mean of per-share P&L with a cluster-robust (CR1) standard error.

    Buckets of one market, or bets on one city-day, are not independent: pass
    the market id (or city+date) as the cluster. t is tested on G − 1 df.
    """
    values = list(values)
    clusters = list(clusters)
    n = len(values)
    m = fmean(values)
    sums: dict = {}
    for v, c in zip(values, clusters):
        sums[c] = sums.get(c, 0.0) + (v - m)
    g = len(sums)
    if g < 2:
        return {"mean": m, "se": float("nan"), "t": float("nan"), "n": n, "clusters": g, "p_two_sided": float("nan")}
    var = sum(s * s for s in sums.values()) / (n * n) * (g / (g - 1))
    se = math.sqrt(var)
    t = m / se if se > 0 else float("inf")
    return {"mean": m, "se": se, "t": t, "n": n, "clusters": g,
            "ci95": (m - _tcrit(g - 1) * se, m + _tcrit(g - 1) * se), "p_two_sided": t_pvalue(t, g - 1)}


def _tcrit(df: float, conf: float = 0.95) -> float:
    lo, hi = 0.0, 50.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if t_sf(mid, df) > (1 - conf) / 2:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cluster_bootstrap_ci(values, clusters, stat=fmean, b: int = 2000, conf: float = 0.95, seed: int = 0):
    """Percentile CI by resampling whole clusters (markets / days) with replacement."""
    groups: dict = {}
    for v, c in zip(values, clusters):
        groups.setdefault(c, []).append(v)
    keys = list(groups)
    rng = random.Random(seed)
    out = []
    for _ in range(b):
        sample = []
        for _k in keys:
            sample.extend(groups[keys[rng.randrange(len(keys))]])
        out.append(stat(sample))
    out.sort()
    lo = out[int((1 - conf) / 2 * b)]
    hi = out[min(b - 1, int((1 + conf) / 2 * b))]
    return (lo, hi)


def time_split(values, times) -> dict:
    """Mean P&L in the first and second half by time — a result must hold in both."""
    pairs = sorted(zip(times, values))
    h = len(pairs) // 2
    a = [v for _, v in pairs[:h]]
    b = [v for _, v in pairs[h:]]
    return {"first_half": (fmean(a) if a else float("nan"), len(a)),
            "second_half": (fmean(b) if b else float("nan"), len(b))}


# ── planning: how much data do we need? ──────────────────────────────────────

def required_n(edge: float, sd: float, alpha: float = 0.05, power: float = 0.8, two_sided: bool = False) -> int:
    """Independent bets needed to tell a mean edge from zero."""
    za = _N.inv_cdf(1 - alpha / (2 if two_sided else 1))
    zb = _N.inv_cdf(power)
    return math.ceil(((za + zb) * sd / edge) ** 2)


def contract_sd(price: float) -> float:
    """Per-share P&L standard deviation of a contract bought at a fair price."""
    return math.sqrt(price * (1 - price))


def bets_needed_for_edge(price: float, edge: float, **kw) -> int:
    """E.g. buying at 0.75 with a true +3¢ edge: how many independent bets to show it?"""
    return required_n(edge, contract_sd(price + edge), **kw)


def expected_max_abs_t(n_tests: int) -> float:
    """Typical largest |t| among n_tests independent null slices (median of the max)."""
    return _N.inv_cdf(1 - (1 - 0.5 ** (1 / n_tests)) / 2)


# ── money ────────────────────────────────────────────────────────────────────

def ev_per_share(q: float, price: float, fee: float = 0.0) -> float:
    return q - price - fee


def roi(q: float, price: float, fee: float = 0.0) -> float:
    return (q - price - fee) / (price + fee)


def break_even_rate(price: float, fee: float = 0.0) -> float:
    return price + fee


def kelly_binary(q: float, price: float, fraction: float = 1.0) -> float:
    """Kelly stake as a fraction of bankroll for a $1 contract bought at `price`.

    f* = (q − price) / (1 − price); 0 when there is no edge. Use a fraction
    (¼–½) because q is an estimate — full Kelly on an overstated q goes broke.
    """
    if not 0 < price < 1:
        return 0.0
    return max(0.0, (q - price) / (1 - price)) * fraction


def risk_of_ruin_mc(q: float, price: float, stake_frac: float, bets: int = 500, ruin_at: float = 0.5,
                    sims: int = 2000, seed: int = 0) -> float:
    """Monte-Carlo chance the bankroll halves (by default) within `bets` bets."""
    rng = random.Random(seed)
    ruined = 0
    for _ in range(sims):
        bank = 1.0
        for _ in range(bets):
            stake = bank * stake_frac
            shares = stake / price
            bank += shares * ((1.0 if rng.random() < q else 0.0) - price)
            if bank <= ruin_at:
                ruined += 1
                break
    return ruined / sims


# ── forecasts ────────────────────────────────────────────────────────────────

def brier(probs, outcomes) -> float:
    probs, outcomes = list(probs), list(outcomes)
    return fmean((p - y) ** 2 for p, y in zip(probs, outcomes))


def log_loss(probs, outcomes, eps: float = 1e-6) -> float:
    return -fmean(math.log(min(max(p, eps), 1 - eps)) if y else math.log(1 - min(max(p, eps), 1 - eps))
                  for p, y in zip(probs, outcomes))


def calibration_table(probs, outcomes, edges=(0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001)):
    """Per probability band: n, mean stated probability, actual win rate and its Wilson CI."""
    rows = []
    pairs = list(zip(probs, outcomes))
    for lo, hi in zip(edges[:-1], edges[1:]):
        cell = [(p, y) for p, y in pairs if lo <= p < hi]
        if cell:
            k = sum(1 for _, y in cell if y)
            rows.append({"band": (lo, min(hi, 1.0)), "n": len(cell), "stated": fmean(p for p, _ in cell),
                         "actual": k / len(cell), "ci95": wilson_ci(k, len(cell))})
    return rows


# ── many tests at once ───────────────────────────────────────────────────────

def holm(pvals) -> list[float]:
    """Holm-adjusted p-values (family-wise error)."""
    pv = list(pvals)
    order = sorted(range(len(pv)), key=lambda i: pv[i])
    adj = [0.0] * len(pv)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, (len(pv) - rank) * pv[i])
        adj[i] = min(1.0, run)
    return adj


def benjamini_hochberg(pvals) -> list[float]:
    """BH-adjusted p-values (false discovery rate)."""
    pv = list(pvals)
    m = len(pv)
    order = sorted(range(m), key=lambda i: pv[i], reverse=True)
    adj = [0.0] * m
    run = 1.0
    for rank, i in enumerate(order):
        run = min(run, pv[i] * m / (m - rank))
        adj[i] = run
    return adj


# ── self-check ───────────────────────────────────────────────────────────────

def _selfcheck() -> None:
    def close(a, b, tol, what):
        assert abs(a - b) <= tol, f"{what}: {a} != {b}"
        print(f"  ok  {what}: {a:.4f}")

    print("stats_toolkit self-check")
    lo, hi = wilson_ci(50, 100)
    close(lo, 0.4038, 5e-4, "Wilson 50/100 lower")
    close(hi, 0.5962, 5e-4, "Wilson 50/100 upper")
    lo, hi = clopper_pearson(50, 100)
    close(lo, 0.3983, 5e-4, "Clopper-Pearson 50/100 lower")
    close(hi, 0.6017, 5e-4, "Clopper-Pearson 50/100 upper")
    close(binom_sf(60, 100, 0.5), 0.02844, 2e-4, "P(X>=60 | n=100, p=.5)")
    close(t_pvalue(2.0, 10), 0.07339, 2e-4, "two-sided p of t=2, df=10")
    close(t_pvalue(1.96, 10_000), 0.05, 1e-3, "two-sided p of t=1.96, df=1e4")
    close(_tcrit(10), 2.2281, 1e-3, "t critical, df=10")
    close(kelly_binary(0.60, 0.50), 0.20, 1e-9, "Kelly q=.60 at .50")
    close(kelly_binary(0.40, 0.50), 0.0, 1e-9, "Kelly with no edge")
    close(required_n(0.03, contract_sd(0.78)), 1179, 1, "bets to show +3c at 0.75 (one-sided, 80%)")
    close(brier([0.7, 0.2], [1, 0]), 0.065, 1e-9, "Brier")
    h = holm([0.01, 0.04, 0.03])
    close(h[0], 0.03, 1e-9, "Holm smallest")
    close(h[1], 0.06, 1e-9, "Holm largest")
    bh = benjamini_hochberg([0.01, 0.04, 0.03])
    close(bh[0], 0.03, 1e-9, "BH smallest")
    close(bh[1], 0.04, 1e-9, "BH largest")
    r = clustered_mean([1, 1, -1, -1, 1, 1], ["a", "a", "b", "b", "c", "c"])
    close(r["mean"], 1 / 3, 1e-9, "clustered mean")
    close(r["se"], 2 / 3, 1e-9, "clustered SE (3 clusters of 2, hand-computed)")
    close(expected_max_abs_t(60), 2.53, 0.01, "typical max |t| among 60 null slices (simulated 2.53)")
    lo, hi = cluster_bootstrap_ci([1, 1, -1, -1, 1, 1], ["a", "a", "b", "b", "c", "c"], b=500)
    assert lo <= 1 / 3 <= hi
    print("  ok  cluster bootstrap brackets the mean")
    print("all checks passed")


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        _selfcheck()
    else:
        print(__doc__)
