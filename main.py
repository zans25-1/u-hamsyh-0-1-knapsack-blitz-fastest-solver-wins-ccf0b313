"""Fast exact 0/1 knapsack solver (Python 3.13, standard library only).

Reads one batch of cases from /input/<id>.in (or $MAKEFUN_INPUT_DIR) and
writes one answer per case to /output/<id>.out (or $MAKEFUN_OUTPUT_DIR).
Input format: first line T, then per case a line
"N W" followed by N lines "weight value". Every answer is the exact
optimal total value.

Method choice per case (every case meets at least one of the four bounds
in the bounty rules):
  * all usable items fit -> their total value (O(n));
  * n * W small -> DP over capacities, with a weight-grouping reduction
    (at most W//w items of weight w can ever be taken, so only the best
    of them are kept);
  * n * (total value) small -> DP over values (min weight per value),
    answered with a suffix-min scan done by itertools.accumulate;
  * n <= 30 -> meet in the middle;
  * otherwise -> a sparse Pareto-frontier DP (safety net; the rules
    guarantee it is never needed).

The two DPs are written as list comprehensions over slices, which is the
fastest pure-Python form measured for this workload. Output is fully
deterministic: running twice yields byte-identical answers.
"""

import os
from bisect import bisect_right
from itertools import accumulate

_DP_CELL_LIMIT = 2_000_000


def _dp_capacity(items, W):
    """Exact DP over capacities. items: (weight, value), 0 < weight <= W,
    value > 0. Returns the best value for capacity exactly W."""
    # Reduction: at most W // w items of weight w fit, so keep only the
    # W // w most valuable of each weight. Any optimal solution using a
    # dropped item can swap it for a kept one of the same weight.
    groups = {}
    for w, v in items:
        g = groups.get(w)
        if g is None:
            groups[w] = [v]
        else:
            g.append(v)
    dp = [0] * (W + 1)
    for w, vals in groups.items():
        k = W // w
        if len(vals) > k:
            vals.sort(reverse=True)
            del vals[k:]
        hi = W + 1 - w
        for v in vals:
            dp[w:] = [a if a >= b else b
                      for a, b in zip(dp[w:], [x + v for x in dp[:hi]])]
    return dp[W]


def _dp_value(items, W):
    """Exact DP over values: dp[v] = min weight achieving value v.
    Returns the largest value achievable within W."""
    total_v = 0
    for _, v in items:
        total_v += v
    INF = 1 << 62  # above any possible total weight (<= 20000 * 10**12)
    dp = [INF] * (total_v + 1)
    dp[0] = 0
    for w, v in items:
        dp[v:] = [a if a <= b else b
                  for a, b in zip(dp[v:], [x + w for x in dp[:total_v + 1 - v]])]
    # g[v] = min weight achieving value >= v; g is non-decreasing in v.
    g = list(accumulate(reversed(dp), min))[::-1]
    return bisect_right(g, W) - 1


def _meet_in_middle(items, W):
    """Exact meet in the middle for n <= 30."""
    half = len(items) // 2
    left = items[:half]
    right = items[half:]
    sums = [(0, 0)]
    for w, v in left:
        sums += [(sw + w, sv + v) for sw, sv in sums]
    r = [(0, 0)]
    for w, v in right:
        r += [(sw + w, sv + v) for sw, sv in r]
    r.sort()
    rw = []
    rv = []
    best = -1
    for w, v in r:
        if v > best:  # keep only Pareto-optimal (weight, value) pairs
            best = v
            rw.append(w)
            rv.append(v)
    ans = 0
    for w, v in sums:
        if w <= W:
            i = bisect_right(rw, W - w) - 1
            if i >= 0:
                t = v + rv[i]
                if t > ans:
                    ans = t
    return ans


def _pareto(items, W):
    """Sparse Pareto-frontier DP. Safety net for cases meeting none of
    the other bounds (the rules guarantee there are none)."""
    from heapq import merge
    frontier = [(0, 0)]  # (weight, value), weights asc, values strictly asc
    for w, v in items:
        new = [(fw + w, fv + v) for fw, fv in frontier if fw + w <= W]
        pruned = []
        best = -1
        for fw, fv in merge(frontier, new):
            if fv <= best:
                continue
            if pruned and pruned[-1][0] == fw:
                pruned[-1] = (fw, fv)  # same weight, better value replaces
            else:
                pruned.append((fw, fv))
            best = fv
        frontier = pruned
    return frontier[-1][1]


def _solve_one(items, W):
    """items: usable (weight <= W), positive-value (weight, value) pairs."""
    n = len(items)
    if n == 0 or W == 0:
        return 0
    sum_w = 0
    sum_v = 0
    for w, v in items:
        sum_w += w
        sum_v += v
    if sum_w <= W:
        return sum_v
    cap_ok = n * W <= _DP_CELL_LIMIT
    val_ok = n * sum_v <= _DP_CELL_LIMIT
    if cap_ok or val_ok:
        dp_cost = min(n * W if cap_ok else 1 << 62,
                      n * sum_v if val_ok else 1 << 62)
        # Meet in the middle beats a big DP when n is small.
        if n <= 30 and (1 << (n // 2 + 1)) * 8 < dp_cost:
            return _meet_in_middle(items, W)
        if cap_ok and (not val_ok or W <= sum_v):
            return _dp_capacity(items, W)
        return _dp_value(items, W)
    if n <= 30:
        return _meet_in_middle(items, W)
    return _pareto(items, W)


def main():
    # The harness mounts the case at /input and collects /output; under
    # the process driver those mounts are named by MAKEFUN_INPUT_DIR /
    # MAKEFUN_OUTPUT_DIR instead (same values in a container).
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    names = sorted(os.listdir(in_dir))
    name = None
    for nm in names:
        if nm.endswith(".in"):
            name = nm
            break
    if name is None:
        name = names[0]
    with open(os.path.join(in_dir, name), "rb") as f:
        data = f.read()
    nums = list(map(int, data.split()))
    out = []
    if nums:
        idx = 1
        t = nums[0]
        for _ in range(t):
            n = nums[idx]
            W = nums[idx + 1]
            idx += 2
            seg = nums[idx:idx + 2 * n]
            idx += 2 * n
            items = [(w, v) for w, v in zip(seg[0::2], seg[1::2])
                     if w <= W and v > 0]
            out.append(str(_solve_one(items, W)))
    os.makedirs(out_dir, exist_ok=True)
    out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
    out_path = os.path.join(out_dir, out_name)
    with open(out_path, "w") as f:
        if out:
            f.write("\n".join(out))
            f.write("\n")
    os.chmod(out_path, 0o644)  # the grader reads outputs as another user


if __name__ == "__main__":
    main()
