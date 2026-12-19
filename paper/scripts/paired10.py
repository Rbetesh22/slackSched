"""tab:paired simulated rows from x_seeds (seeds 1-10, one machine) + determinism checks.
usage: paired10.py X_SEEDS.jsonl RESULTS_DIR"""
import json, sys, math, statistics as st
X, RES = sys.argv[1], sys.argv[2]
def rows(p):
    out = {}
    for l in open(p):
        try: d = json.loads(l)
        except ValueError: continue
        if "error" not in d: out[d["key"]] = d
    return out
xs = rows(X)
print("x_seeds runs:", len(xs), " total wall (s):", round(sum(d["wall"] for d in xs.values()), 0))
SKIP = {"wall", "out_dir", "key"}
def cmp(name, ref):
    n = same = 0; worst = (0, None)
    for k, d in xs.items():
        if k in ref:
            n += 1; r = ref[k]
            diffs = [(abs(d[m] - r[m]), m) for m in d if m not in SKIP and m in r and isinstance(d[m], (int, float))
                     and isinstance(r[m], (int, float)) and not (math.isinf(d[m]) and math.isinf(r[m]))
                     and not (d[m] != d[m] and r[m] != r[m]) and d[m] != r[m]]
            if not diffs: same += 1
            else: worst = max(worst, max(diffs, key=lambda x: x[0]) + (json.loads(k)["strategy"], json.loads(k)["load"], json.loads(k)["seed"]))
    print(f"vs {name}: {n} shared keys, {same} identical on every numeric metric; worst diff {worst}")
for f in ("x_rewindow", "x_late", "w1_main"):
    cmp(f, rows(f"{RES}/{f}.jsonl"))
# x_late EDF-Triage vs w1_main-keyed EDF-Triage, same machine (variant label only)
D = {}
for d in xs.values(): D[(d["variant"], d["strategy"], d["load"], d["seed"])] = d
ok = all(D[("x_late", "edf_triage", L, s)][m] == D[("w1_main", "edf_triage", L, s)][m]
         for L in (1.0, 1.2) for s in range(1, 11) for m in ("chat_ontime_mid", "batch_ontime_mid", "chat_ontime"))
print("EDF-Triage x_late vs w1_main variant identical (10 seeds x 2 loads):", ok)

T = {3: 4.303, 10: 2.262}
def paired(a, b, L, met, seeds, va="w1_main", vb="w1_main"):
    d = [100 * (D[(va, a, L, s)][met] - D[(vb, b, L, s)][met]) for s in seeds]
    m, sd = st.mean(d), st.stdev(d); h = T[len(d)] * sd / math.sqrt(len(d))
    return dict(mean=m, sd=sd, lo=m - h, hi=m + h, mn=min(d), mx=max(d), pos=sum(x > 0 for x in d), neg=sum(x < 0 for x in d), d=d)
COMP = [("EDF-Tri. - Tiers", "edf_triage", "tiers", "w1_main", "w1_main"),
        ("EDF-Tri. - LLF", "edf_triage", "llf", "w1_main", "w1_main"),
        ("Tiers - LLF", "tiers", "llf", "w1_main", "w1_main"),
        ("EDF-Tri. - Late", "edf_triage", "edf_late", "x_late", "x_late")]
for met, loads in (("chat_ontime_mid", (1.0, 1.2)), ("batch_ontime_mid", (1.0, 1.2))):
    print(f"\n== {met}")
    for lab, a, b, va, vb in COMP:
        for L in loads:
            for seeds in (range(1, 4), range(1, 11)):
                r = paired(a, b, L, met, list(seeds), va, vb)
                print(f"{lab:18s} {int(L*100):3d} n={len(seeds):2d} mean {r['mean']:6.2f} sd {r['sd']:5.2f} "
                      f"range {r['mn']:6.1f}..{r['mx']:6.1f} CI {r['lo']:6.2f},{r['hi']:6.2f} +{r['pos']}/-{r['neg']}  "
                      + "/".join(f"{x:.1f}" for x in r["d"]))
print("\n== policy means, seeds 1-10 (x100)")
for v, p in [("w1_main", "edf_triage"), ("w1_main", "tiers"), ("w1_main", "llf"), ("x_late", "edf_late")]:
    for L in (1.0, 1.2):
        c = [100 * D[(v, p, L, s)]["chat_ontime_mid"] for s in range(1, 11)]
        b = [100 * D[(v, p, L, s)]["batch_ontime_mid"] for s in range(1, 11)]
        c3 = [100 * D[(v, p, L, s)]["chat_ontime_mid"] for s in range(1, 4)]
        b3 = [100 * D[(v, p, L, s)]["batch_ontime_mid"] for s in range(1, 4)]
        print(f"{p:11s} {int(L*100)} chat {st.mean(c):.1f} (sd {st.stdev(c):.1f}; s1-3 {st.mean(c3):.1f})  batch {st.mean(b):.1f} (sd {st.stdev(b):.1f}; s1-3 {st.mean(b3):.1f})")
