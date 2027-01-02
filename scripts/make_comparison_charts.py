"""Charts for library/hybrid-dickson-48v-12v-bidir (run by `make figures`): loss breakdown per topology,
loss against inductor volume (both ESTIMATE), and the published measurements (MEASURED)."""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["svg.hashsalt"] = "watt-forge"
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from watt_forge.library.hybrid_dickson import GROUPS  # noqa: E402
from watt_forge.style import LIGHT as T, apply_mpl  # noqa: E402

DIR = ROOT / "library" / "hybrid-dickson-48v-12v-bidir"
OUT = DIR / "figures"
OUT.mkdir(exist_ok=True)
S = T["series"]
apply_mpl(T)
matplotlib.rcParams["axes.axisbelow"] = True


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=160, bbox_inches="tight")
    fig.savefig(OUT / f"{name}.svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)


def note(fig, text, y=-0.02):
    fig.text(0.01, y, text, ha="left", va="top", fontsize=8.5, color=T["text2"])


def loss_breakdown(r):
    fig, ax = plt.subplots(figsize=(9.4, 5.2))
    rows, y = [], 0.0
    for k in "MCRH":
        for tag, lab in (("down", "48 V to 12 V"), ("up", "12 V to 48 V")):
            rows.append((y, r["points"][k][tag], lab))
            y += 0.8
        ax.text(-0.012, y - 1.2, r["points"][k]["name"].replace(": ", "\n"), transform=ax.get_yaxis_transform(),
                ha="right", va="center", fontsize=9.5, color=T["text"])
        y += 0.55
    for yy, p, lab in rows:
        x = 0.0
        for g, c in zip(GROUPS, S):
            w = p["losses"][g]
            if w > 0:
                ax.barh(yy, w, left=x, height=0.62, color=c, edgecolor=T["surface"], linewidth=1.5)
                x += w
        ax.text(x + 0.2, yy, f"{x:.1f} W, {100 * p['eta_full']:.1f} %  ({lab})", va="center", fontsize=8.5, color=T["text2"])
    pz = r["piezo"]
    ax.barh(y, pz["loss_for_rated"], height=0.62, color=S[6], edgecolor=T["surface"], linewidth=1.5)
    ax.text(pz["loss_for_rated"] + 0.2, y, f"{pz['loss_for_rated']:.1f} W in the discs ALONE,\n"
            f"if {pz['resonators_for_rated']:,} of them shared 300 W", va="center", fontsize=8.5, color=T["text2"])
    ax.text(-0.012, y, "Piezoelectric\nthe measured PZT disc", transform=ax.get_yaxis_transform(), ha="right", va="center",
            fontsize=9.5, color=T["text"])
    ax.set(xlim=(0, 23), yticks=[], xlabel="Loss at 300 W out (W)")
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    h = [plt.Rectangle((0, 0), 1, 1, color=c) for c in S[:7]]
    fig.legend(h, list(GROUPS) + ["Resonator"], ncol=7, loc="upper left", bbox_to_anchor=(0.0, 0.945), fontsize=8.5,
               columnspacing=1.1, handlelength=1.0)
    fig.suptitle("ESTIMATE: where 300 W converters lose their power, by topology and direction", x=0.01, ha="left",
                 fontsize=12.5, fontweight="semibold", y=0.985)
    fig.subplots_adjust(top=0.87, left=0.24)
    note(fig, "First-order model, 48 V, junctions at 80 °C, EPC2302 throughout, 1 cm³ inductor core for magnetic and hybrid. "
              "Board copper, sensing and controller power are left out.\nThe two 4:1 converters do not regulate. "
              "Nothing here has been built or measured.", y=0.02)
    save(fig, "loss_breakdown")


def inductor_volume(r):
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    v = [x["volume"] * 1e6 for x in r["pareto"]]
    for k, c, lab in (("M", S[0], "Two-level buck"), ("H", S[2], "3:1 hybrid Dickson")):
        y = [x[k]["loss"] for x in r["pareto"]]
        ax.plot(v, y, color=c, marker="o", markersize=6, label=lab)
    ax.set(xscale="log", ylim=(0, 26), xlabel="Inductor core volume (cm³, log scale)", ylabel="Loss at 300 W out (W)")
    ax.set_xticks(v, [f"{x:g}" for x in v])
    ax.minorticks_off()
    ax.legend(loc="upper right")
    x0 = r["m_volume_for_h_loss"] * 1e6
    ax.annotate(f"Above about {x0:.0f} cm³ the plain\nbuck loses less than the board's\nhybrid does with 1 cm³", (x0, 4.77), (2.2, 11.5), fontsize=9,
                color=T["text2"], arrowprops=dict(arrowstyle="-", color=T["muted"], lw=1))
    ax.set_title("ESTIMATE: the hybrid wins only while the inductor has to be small", pad=12)
    note(fig, "Each point is re-optimised (frequency, inductance, turns) for lowest loss at half load. 48 V to 12 V.")
    save(fig, "inductor_volume")


def measured(m, refs):
    rows = sorted(m["rows"], key=lambda x: ("ABC".index(x["tier"]), "MCHP".index(x["mechanism"])))
    col = {"M": S[0], "C": S[1], "H": S[2], "P": S[6]}
    name = {"M": "Magnetic", "C": "Capacitive", "H": "Hybrid", "P": "Piezoelectric"}
    fig, ax = plt.subplots(figsize=(9.4, 5.6))
    y, tier, ticks, labs = 0.0, None, [], []
    head = {"A": "Tier A, same job: 48 V to 11-15 V, at least 100 W", "B": "Tier B, context: 48 V in, other output, or power low or not stated",
            "C": "Tier C, mechanism only: other voltages"}
    for x in rows:
        if x["tier"] != tier:
            tier = x["tier"]
            y += 0.5
            ax.text(86.1, y, head[tier], fontsize=9.5, fontweight="semibold", va="center")
            y += 0.85
        c = col[x["mechanism"]]
        a, b = x["eta_peak"], x["eta_full"]
        if a and b:
            ax.plot([a, b], [y, y], color=c, lw=2, zorder=2)
        if a:
            ax.plot(a, y, "o", ms=9, mfc=T["surface"], mec=c, mew=2, zorder=3)
        if b:
            ax.plot(b, y, "o", ms=9, color=c, zorder=3)
        ref = refs[x["ref"]]
        who = ref["authors"].split(",")[0].replace("Efficient Power Conversion (EPC)", "EPC board").replace(" et al.", "")
        volts = f"{x['vin']:g} to {x['vout']:g} V" if x["vin"] else "voltages not stated"
        watts = f"{x['pout_w']:g} W" if x["pout_w"] else "power not stated"
        ticks.append(y)
        labs.append(f"{who} {ref['year']}: {volts}, {watts}")
        y += 0.8
    ax.set(ylim=(y, 0), xlim=(86, 100), xlabel="Published efficiency (%)")
    ax.set_yticks(ticks, labs)
    ax.grid(axis="y", visible=False)
    ax.tick_params(length=0)
    h = [plt.Line2D([], [], marker="o", ls="", ms=8, color=col[k]) for k in "MCHP"]
    h += [plt.Line2D([], [], marker="o", ls="", ms=8, mfc=T["surface"], mec=T["text2"], mew=2),
          plt.Line2D([], [], marker="o", ls="", ms=8, color=T["text2"])]
    fig.legend(h, [name[k] for k in "MCHP"] + ["open: peak", "filled: full load"], ncol=6, loc="upper left",
               bbox_to_anchor=(0.0, 0.955), fontsize=9, columnspacing=1.3, handletextpad=0.3)
    fig.suptitle("MEASURED by others: published hardware, not this project's", x=0.01, ha="left", fontsize=12.5,
                 fontweight="semibold", y=0.985)
    fig.subplots_adjust(top=0.89, left=0.32)
    note(fig, "Gate-drive loss is included in some and not in others; measured.json lists every condition. "
              "Only tier A rows compare like with like.\nEach is a best case from its own authors.", y=0.03)
    save(fig, "measured")


def reversal():
    """Closed-loop run with a change of power direction, with and without the balance step."""
    from watt_forge.library import hd_control as hc
    fig, axs = plt.subplots(3, 1, figsize=(8.6, 6.6), sharex=True)

    def profile(k):
        return (hc.STEP_DOWN, 25.0) if k < 900 else (hc.STEP_UP, 6.0) if k < 1800 else (hc.STEP_DOWN, 8.0)
    runs = [("balance step on", hc.balance_step, S[0]), ("balance trim held at zero", hc.no_trim, S[1])]
    for name, step, c in runs:
        r = hc.bench(profile, balance=step, cycles=2700, skew=0.0045)["rows"]
        t = [1000 * x[0] for x in r]
        axs[0].plot(t, [x[4] for x in r], color=c, lw=1.6, label=name)
        axs[1].plot(t, [x[2] / 12 * 100 for x in r], color=c, lw=1.6)
        axs[2].plot(t, [x[3] - 2 / 3 * x[1] for x in r], color=c, lw=1.6)
        if r[-1][7] == hc.FAULT:
            axs[2].plot(t[-1], r[-1][3] - 2 / 3 * r[-1][1], "o", ms=8, color=c)
            axs[2].annotate("flying-capacitor\nfault: switched off", (t[-1], r[-1][3] - 2 / 3 * r[-1][1]), (t[-1] + 1.2, -3.6),
                            fontsize=9, color=T["text2"], arrowprops=dict(arrowstyle="-", color=T["muted"], lw=1))
    axs[0].axhline(0, color=T["muted"], lw=0.8)
    axs[0].set_ylabel("Inductor\ncurrent (A)")
    axs[1].set_ylabel("12 V side\n(% of 12 V)")
    axs[2].set_ylabel("C2 voltage\nerror (V)")
    axs[2].set_xlabel("Time (ms)")
    axs[2].set_ylim(-5, 3)
    axs[0].set_ylim(-36, 44)
    for x0, lab in ((0.1, "48 V to 12 V"), (6.1, "12 V to 48 V"), (12.1, "48 V to 12 V")):
        axs[0].text(x0, 41, lab, va="top", fontsize=9, color=T["text2"])
    for ax in axs:
        ax.axvline(6, color=T["muted"], lw=0.8)
        ax.axvline(12, color=T["muted"], lw=0.8)
    fig.legend(loc="upper left", bbox_to_anchor=(0.0, 0.955), ncol=2, fontsize=9)
    fig.suptitle("SIMULATED: power reversal with A pulses 10 ns too long", x=0.01, ha="left", fontsize=12.5,
                 fontweight="semibold", y=0.99)
    fig.subplots_adjust(top=0.89, left=0.13)
    note(fig, "Integer controller and switching power stage together, one step per 150 kHz cycle. The load on the regulated side "
              "changes at once.\nBoth runs have the same 10 ns gate-delay mismatch; the only difference is the balance step.", y=0.03)
    save(fig, "reversal")


if __name__ == "__main__":
    res = json.loads((DIR / "results.json").read_text())
    loss_breakdown(res)
    reversal()
    inductor_volume(res)
    measured(json.loads((DIR / "measured.json").read_text()),
             {x["id"]: x for x in json.loads((ROOT / "data/references.json").read_text())["references"]})
