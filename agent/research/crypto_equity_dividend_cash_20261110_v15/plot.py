"""Plot audit counts and actual frozen native claim balances, not new returns."""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(HERE / "runtime/matplotlib"))


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd

    read = lambda name: json.loads((HERE / name).read_text())
    events = pd.DataFrame(read("event_catalog.json"))
    accounts = read("native_account_exposure.json")
    symbols = ["0005.HK", "0001.HK", "0388.HK", "0700.HK", "0939.HK", "0941.HK",
               "1299.HK", "1398.HK", "2318.HK", "2800.HK", "3988.HK"]
    counts = events.groupby("symbol").size().reindex(symbols)
    late = events[events.timing_admission == "REJECT_EXDATE_FINAL_FX"].groupby("symbol").size().reindex(symbols, fill_value=0)
    assert counts.sum() == 176 and late.sum() == 19
    rows = pd.DataFrame({"symbol": symbols, "dividend_events": counts.to_numpy(), "confirmed_late_final_fx": late.to_numpy()})
    rows.to_csv(HERE / "coverage_chart_rows.csv", index=False)
    balances = {r["key"]: r["permanently_unspendable_dividend_claims_hkd"] / 1000 for r in accounts}
    pd.DataFrame(accounts).drop(columns=["accrued_by_symbol"]).to_csv(HERE / "account_chart_rows.csv", index=False)
    policies = ["off", "buffer", "feasible", "combined"]
    labels = ["Baseline", "Rank buffer", "Feasibility", "Combined"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.fonttype": "none"})
    exports = []
    for variant in ["normal", "narrow", "grayscale"]:
        narrow, gray = variant == "narrow", variant == "grayscale"
        fig, axes = plt.subplots(2, 1, figsize=(6.4, 8.6) if narrow else (10, 7.3))
        fig.subplots_adjust(left=.13 if narrow else .09, right=.97, bottom=.12, top=.82, hspace=.65 if narrow else .6)
        fig.suptitle("HK dividends: timing gaps affect research", x=.13 if narrow else .09, y=.97, ha="left", fontsize=14)
        fig.text(.13 if narrow else .09, .925, "176 original events | All 176 lack payment dates", fontsize=10.5)
        fig.text(.13 if narrow else .09, .89, "Audit only: no corrected NAV or new backtest", fontsize=10.5)
        colors = ["#6B6B6B", "#C7C7C7"] if gray else ["#B65734", "#CFD7DE"]
        x = np.arange(len(symbols))
        axes[0].bar(x, late, color=colors[0], label="Final FX confirmed after ex-date (19)", hatch="//" if gray else None)
        axes[0].bar(x, counts - late, bottom=late, color=colors[1], label="Timing contract still unresolved (157)")
        for i, value in enumerate(counts):
            axes[0].text(i, value + .5, str(value), ha="center", fontsize=9)
        axes[0].set_xticks(x, [s.split(".")[0] for s in symbols], rotation=45 if narrow else 0)
        axes[0].set_ylabel("Dividend events")
        axes[0].set_ylim(0, 32)
        axes[0].set_title("A. Event catalog, 2018-02-22 to 2026-09-14", loc="left", fontsize=11)
        axes[0].legend(frameon=False, loc="upper right", fontsize=8.5 if narrow else 9)
        axes[0].set_xlabel("Hong Kong stock code (2800 is benchmark ETF)")
        x = np.arange(4)
        for offset, window, color, hatch in [(-.19, "full", "#515B65" if not gray else "#505050", ""),
                                               (.19, "replay", "#4D90B1" if not gray else "#B8B8B8", "//")]:
            vals = [balances[f"HK_{window}_{policy}_standard_gross"] for policy in policies]
            axes[1].bar(x + offset, vals, width=.36, color=color, hatch=hatch if gray else None,
                        label="2021-2026 full" if window == "full" else "2024-2026 replay")
            for i, value in enumerate(vals):
                axes[1].text(i + offset, value + .45, f"{value:.1f}", ha="center", fontsize=9)
        axes[1].set_xticks(x, labels)
        axes[1].set_ylim(0, 41)
        axes[1].set_ylabel("Unspendable claims (HKD 000)")
        axes[1].set_title("B. Existing native accounts: accrued dividends", loc="left", fontsize=11)
        axes[1].legend(frameon=False, loc="upper left", fontsize=9)
        for ax in axes:
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", color="#E6E9EC", linewidth=.6)
            ax.set_axisbelow(True)
        fig.text(.13 if narrow else .09, .038, "Standard costs / gross claims | Same old account paths, not causal impact.\nPayment dates are issuer dates; broker credit and tax remain separate.", fontsize=8.5)
        path = HERE / ("dividend_audit" + ("" if variant == "normal" else "_" + variant) + ".png")
        fig.savefig(path, dpi=150, facecolor="white")
        if variant == "normal":
            fig.savefig(HERE / "dividend_audit.svg", facecolor="white")
        plt.close(fig)
        exports.append(str(path))
    hashes = {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in
              ["event_catalog.json", "native_account_exposure.json", "coverage_chart_rows.csv", "account_chart_rows.csv"]}
    (HERE / "chart_sources.json").write_text(json.dumps({"source_sha256": hashes, "exports": exports,
        "new_backtests": 0, "no_truncation_or_sampling": True,
        "counts_and_actual_claims_only": True}, indent=2) + "\n")
    print("Rendered audit normal/narrow/grayscale figures")


if __name__ == "__main__":
    main()
