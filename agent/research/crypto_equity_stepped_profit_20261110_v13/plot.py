"""Compare both currencies only as separately normalized native account NAVs."""

import os
from pathlib import Path

from common import HERE, read, save, sha

os.environ.setdefault("MPLCONFIGDIR", str(HERE / "runtime/matplotlib"))


def main():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd

    result = read(HERE / "results.json")
    rows = {
        (r["market"], r["policy"]): r
        for r in result["accounts"]
        if r["window"] == "full" and r["cost"] == "standard" and r["claim"] == "gross"
    }
    assert set(rows) == {(m, p) for m in ["US", "HK"] for p in ["off", "on"]}
    assert all(r["complete"] for r in rows.values())
    data = {}
    sources = {}
    chart = []
    for market in ["US", "HK"]:
        frame = pd.DataFrame()
        for policy in ["off", "on"]:
            row = rows[market, policy]
            run = Path(row["run_dir"])
            f = run / "artifacts/equity.csv"
            equity = pd.read_csv(f, index_col=0, parse_dates=True).equity
            initial = read(run / "config.json")["initial_cash"]
            assert initial == (10000 if market == "US" else 100000)
            nav = equity / initial
            peak = np.maximum.accumulate(np.r_[1.0, nav])[1:]
            frame[policy + "_nav"] = nav
            frame[policy + "_drawdown_pct"] = (nav / peak - 1) * 100
            assert abs(frame[policy + "_drawdown_pct"].min() / 100 - row["max_drawdown"]) < 1e-12
            sources[market + "_" + policy] = {
                "run_dir": str(run),
                "path": str(f),
                "sha256": sha(f),
                "initial_cash": initial,
                "currency": "USD" if market == "US" else "HKD",
            }
        assert frame.notna().all().all()
        data[market] = frame
        for date, row in frame.iterrows():
            chart.append({"market": market, "date": str(date.date()), **row.to_dict()})
    pd.DataFrame(chart).to_csv(HERE / "chart_rows.csv", index=False)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10.5,
            "axes.labelcolor": "#30353A",
            "text.color": "#30353A",
            "axes.edgecolor": "#7E858C",
            "xtick.color": "#30353A",
            "ytick.color": "#30353A",
            "svg.fonttype": "none",
        }
    )
    exports = []
    for variant in ["normal", "narrow", "grayscale"]:
        narrow = variant == "narrow"
        if narrow:
            fig, axs = plt.subplots(4, 1, figsize=(6.4, 11), gridspec_kw={"height_ratios": [2, 1, 2, 1]})
            axes = {"US": (axs[0], axs[1]), "HK": (axs[2], axs[3])}
            fig.subplots_adjust(top=0.86, bottom=0.10, left=0.13, right=0.97, hspace=0.58)
        else:
            fig, axs = plt.subplots(2, 2, figsize=(12, 6.4), gridspec_kw={"height_ratios": [2, 1]})
            axes = {"US": (axs[0, 0], axs[1, 0]), "HK": (axs[0, 1], axs[1, 1])}
            fig.subplots_adjust(top=0.76, bottom=0.16, left=0.075, right=0.98, hspace=0.13, wspace=0.23)
        left = 0.13 if narrow else 0.075
        fig.suptitle("Stepped profit guard: native account replay", x=left, y=0.985, ha="left", fontsize=14)
        fig.text(
            left, 0.945 if narrow else 0.925, "Standard costs | Gross unavailable claims | Daily close NAV", fontsize=10
        )
        fig.text(
            left,
            0.915 if narrow else 0.89,
            "Separate USD 10,000 / HKD 100,000 accounts; no currency aggregation",
            fontsize=9.5,
        )
        for market in ["US", "HK"]:
            frame = data[market]
            top, bottom = axes[market]
            title = "US: ADX entry baseline" if market == "US" else "HK: original research baseline"
            top.set_title(
                title + "\n" + str(frame.index[0].date()) + " to " + str(frame.index[-1].date()),
                loc="left",
                fontsize=10.5,
                pad=9,
            )
            for policy in ["off", "on"]:
                color = (
                    {"off": "#303030", "on": "#858585"}[policy]
                    if variant == "grayscale"
                    else {"off": "#51565B", "on": "#3267AA"}[policy]
                )
                style = "-" if policy == "off" else "--"
                label = "Matched baseline" if policy == "off" else "Stepped profit guard"
                top.plot(frame.index, frame[policy + "_nav"], color=color, linestyle=style, linewidth=1.8, label=label)
                bottom.plot(frame.index, frame[policy + "_drawdown_pct"], color=color, linestyle=style, linewidth=1.8)
            top.legend(loc="upper left", frameon=False, fontsize=9.5)
            top.set_ylabel("NAV (initial = 1)")
            bottom.set_ylabel("Drawdown (%)")
            top.axhline(1, color="#9AA0A6", linewidth=0.7)
            bottom.axhline(0, color="#9AA0A6", linewidth=0.7)
            ticks = (
                [frame.index[0], pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01"), frame.index[-1]]
                if market == "US"
                else [frame.index[0], pd.Timestamp("2023-01-01"), pd.Timestamp("2025-01-01"), frame.index[-1]]
            )
            for ax in [top, bottom]:
                ax.spines[["top", "right"]].set_visible(False)
                ax.grid(axis="y", color="#E4E7EA", linewidth=0.6)
                ax.set_xlim(frame.index[0], frame.index[-1])
                ax.set_xticks(ticks)
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
                ticklabels = ax.get_xticklabels()
                ticklabels[0].set_ha("left")
                ticklabels[-1].set_ha("right")
            top.tick_params(labelbottom=False)
            bottom.set_xlabel("Session date")
        fig.text(
            left,
            0.035,
            "Native fees, slippage, settlement and corporate-action assumptions.\nHistorical research; no independent forward validation.",
            fontsize=9,
        )
        f = HERE / ("native_comparison" + ("" if variant == "normal" else "_" + variant) + ".png")
        fig.savefig(f, dpi=150, facecolor="white")
        exports.append(str(f))
        if variant == "normal":
            fig.savefig(HERE / "native_comparison.svg", facecolor="white")
        plt.close(fig)
    save(
        HERE / "chart_sources.json",
        {
            "scope": "US andHK full/standard/gross;no currency aggregation",
            "native_NAV_sources": sources,
            "chart_rows_sha256": sha(HERE / "chart_rows.csv"),
            "source_results_sha256": sha(HERE / "results.json"),
            "all_native_sessions": True,
            "exports": exports,
            "grayscale_has_redundant_line_styles": True,
            "independent_forward_validation": False,
        },
    )
    print("Rendered normal/narrow/grayscale from both verified native accounts")


if __name__ == "__main__":
    main()
