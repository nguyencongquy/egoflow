import pandas as pd, numpy as np

f, s, d = [
    pd.read_csv(x + ".csv", dtype={"case": str})
    for x in ["fits", "segments", "decisions"]
]
for x in [False, True]:
    print("external", x)
    a = f[f.case.str.startswith("X") == x].copy()
    a["lost"] = a.before * (1 - a.after)
    a["gain"] = a.after * (1 - a.before)
    a["proposed"] = a.why == "Xem bản fit"
    print(
        a.groupby("mode")[
            [
                "before",
                "after",
                "proposed",
                "lost",
                "gain",
                "xyz0",
                "xyz1",
                "yaw0",
                "yaw1",
            ]
        ]
        .sum()
        .round(2),
        a.groupby("mode").size(),
    )
    b = s[s.case.str.startswith("X") == x]
    print(
        b[b.policy.isin(["adaptive", "fixed4", "fixed8", "end"])]
        .groupby(["mode", "policy"])[
            [
                "gap",
                "valid",
                "good",
                "total",
                "errors",
                "complete",
                "usable",
                "anchor_ok",
            ]
        ]
        .sum()
    )
    if x:
        q = b[b["mode"] == "clean"]
        m = q[q.policy == "adaptive"]
        p = q[q.policy.str.isnumeric()].pivot(
            index="case", columns="gap", values="usable"
        )
        print("matched", p[m.gap.tolist()].mean(axis=1).sum(), m.gap.value_counts())
        print(m.groupby("gap")[["complete", "usable", "valid"]].sum())
    else:
        print(
            b[(b.policy == "adaptive") & (b["mode"] == "clean")].to_string(index=False)
        )
