"""Standalone research figures from independently reconciled native NAV artifacts."""

from pathlib import Path
import os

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
    rows = {r["policy"]: r for r in result["accounts"] if r["window"] == "full"
            and r["cost"] == "standard" and r["claim"] == "gross"}
    assert set(rows) == {"off", "buffer", "feasible", "combined"} and all(r["complete"] for r in rows.values())
    data, sources = pd.DataFrame(), {}
    for policy, row in rows.items():
        run = Path(row["run_dir"])
        path = run / "artifacts/equity.csv"
        equity = pd.read_csv(path, index_col=0, parse_dates=True).equity
        initial = read(run / "config.json")["initial_cash"]
        assert initial == 100000
        nav = equity / initial
        peak = np.maximum.accumulate(np.r_[1.0, nav.to_numpy()])[1:]
        data[policy + "_nav"] = nav
        data[policy + "_drawdown_pct"] = (nav / peak - 1) * 100
        assert abs(data[policy + "_drawdown_pct"].min() / 100 - row["max_drawdown"]) < 1e-12
        sources[policy] = {"run_dir": str(run), "path": str(path), "sha256": sha(path),
            "initial_cash_HKD": initial, "final_nav": float(nav.iloc[-1]), "max_daily_close_drawdown": row["max_drawdown"]}
    assert data.notna().all().all() and len(data) > 1000
    assert data.index[0].strftime("%Y-%m-%d") == "2021-01-04" and data.index[-1].strftime("%Y-%m-%d") == "2026-09-30"
    data.to_csv(HERE / "chart_rows.csv", index_label="date")
    palette = {"off": "#51565B", "buffer": "#3267AA", "feasible": "#B36B2E", "combined": "#22805C"}
    styles = {"off": "-", "buffer": "--", "feasible": ":", "combined": "-."}
    labels = {"off": "Original baseline", "buffer": "Rank buffer", "feasible": "Feasibility control", "combined": "Buffer + feasibility"}
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5,
        "axes.labelcolor": "#30353A", "text.color": "#30353A", "axes.edgecolor": "#7E858C",
        "xtick.color": "#30353A", "ytick.color": "#30353A", "svg.fonttype": "none"})
    exports = []
    for variant in ["normal", "narrow", "grayscale"]:
        narrow = variant == "narrow"
        fig, axes = plt.subplots(2, 1, figsize=(6.4, 7.2) if narrow else (10, 6.3), sharex=True,
            gridspec_kw={"height_ratios": [2, 1]})
        fig.subplots_adjust(top=.81, bottom=.16, left=.12 if narrow else .09, right=.97, hspace=.13)
        fig.suptitle("HK strategies: native account replay", x=.12 if narrow else .09, y=.97, ha="left", fontsize=14)
        fig.text(.12 if narrow else .09, .925, "2021-01-04 to 2026-09-30 | Standard costs", fontsize=10.5)
        fig.text(.12 if narrow else .09, .89, "HKD 100,000 initial cash | Daily close NAV", fontsize=10.5)
        for policy in ["off", "buffer", "feasible", "combined"]:
            color = ({"off": "#303030", "buffer": "#858585", "feasible": "#6A6A6A", "combined": "#4D4D4D"}[policy] if variant == "grayscale" else palette[policy])
            axes[0].plot(data.index, data[policy + "_nav"], color=color, linestyle=styles[policy], linewidth=1.8, label=labels[policy])
            axes[1].plot(data.index, data[policy + "_drawdown_pct"], color=color, linestyle=styles[policy], linewidth=1.8)
        axes[0].set_ylabel("NAV (initial = 1)")
        axes[1].set_ylabel("Drawdown (%)")
        axes[1].set_xlabel("Session date")
        axes[0].legend(loc="upper left", frameon=False, fontsize=10.5)
        axes[0].axhline(1, color="#9AA0A6", linewidth=.7)
        axes[1].axhline(0, color="#9AA0A6", linewidth=.7)
        for ax in axes:
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", color="#E4E7EA", linewidth=.6)
        ticks = ([data.index[0], pd.Timestamp("2023-01-01"), pd.Timestamp("2025-01-01"), data.index[-1]]
                 if narrow else [data.index[0], *pd.date_range("2022-01-01", "2026-01-01", freq="YS"), data.index[-1]])
        axes[1].set_xticks(ticks)
        axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
        tick_labels = axes[1].get_xticklabels()
        tick_labels[0].set_ha("left")
        tick_labels[-1].set_ha("right")
        axes[1].set_xlim(data.index[0], data.index[-1])
        fig.text(.12 if narrow else .09, .047,
            "Model fees, slippage and native settlement/action assumptions.\nHistorical research; no independent forward validation.", fontsize=9)
        file = HERE / ("native_comparison" + ("" if variant == "normal" else "_" + variant) + ".png")
        fig.savefig(file, dpi=150, facecolor="white")
        exports.append(str(file))
        if variant == "normal":
            fig.savefig(HERE / "native_comparison.svg", facecolor="white")
        plt.close(fig)
    save(HERE / "chart_sources.json", {"question": "Did rank exit buffering and native entry feasibility improve the matched native HK account NAV and drawdown?",
        "scope": "HK/full/standard/gross;overlapping historical research,not prospective",
        "native_NAV_sources": sources, "series_units": "normalized native HKD NAV and percentage daily-close peak drawdown",
        "chart_rows_sha256": sha(HERE / "chart_rows.csv"), "source_results_sha256": sha(HERE / "results.json"),
        "exports": exports, "truncation_or_sampling": False, "grayscale_uses_redundant_line_styles": True,
        "branding": "Vibe-Trading third-party project research figure;no OpenAI research affiliation implied"})
    print("Rendered normal/narrow/grayscale exports from all native sessions")


if __name__ == "__main__":
    main()
