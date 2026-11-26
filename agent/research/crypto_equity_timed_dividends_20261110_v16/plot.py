"""Show native technical fixture clocks; no investment return chart."""
import os

from common import HERE, read, save, sha

os.environ.setdefault("MPLCONFIGDIR", str(HERE / "runtime/matplotlib"))


def main():
    import json
    from pathlib import Path
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    import numpy as np
    import pandas as pd

    result = read(HERE / "results.json")
    chosen = {r["key"]: r for r in result["accounts"] if r["kind"] == "synthetic_integration" and "_USD_" in r["key"]}
    data, sources = pd.DataFrame(), {}
    for key, row in chosen.items():
        run = Path(row["run_dir"])
        directory = run / "artifacts"
        equity = pd.read_csv(directory / "equity.csv", index_col=0, parse_dates=True)
        marks = pd.DataFrame(read(directory / "timed_dividend_journal.json"))
        series = marks.set_index(pd.to_datetime(marks.date)).amount_hkd
        # After settlement, carrying the fixed valuation is for this diagram;
        # it is cash, not a second unpaid entitlement.
        name = "late_notice_zero" if "late_notice_zero" in key else "known_payment_gross"
        data[name] = series.reindex(equity.index).ffill().fillna(0.)
        sources[key] = {str(directory / f): sha(directory / f) for f in ["timed_dividend_journal.json", "equity.csv", "fills.jsonl"]}
        if name == "known_payment_gross":
            fills = [json.loads(x) for x in (directory / "fills.jsonl").read_text().splitlines() if x]
            changes = pd.Series(0., index=equity.index)
            for fill in fills:
                if fill["symbol"] == "0001.HK":
                    changes.loc[pd.Timestamp(fill["timestamp"])] += fill["signed_quantity"]
            data["native_second_asset_shares"] = changes.cumsum()
    assert len(data) == 13 and abs(data.loc["2025-01-08", "known_payment_gross"] - 71.1) < 1e-8
    assert data.loc["2025-01-13", "native_second_asset_shares"] == 7
    data.to_csv(HERE / "clock_chart_rows.csv", index_label="date")
    display = data.loc["2025-01-03":"2025-01-15"]
    x = np.arange(len(display))
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.fonttype": "none"})
    exports = []
    for variant in ["normal", "narrow", "grayscale"]:
        narrow, gray = variant == "narrow", variant == "grayscale"
        fig, axes = plt.subplots(2, 1, figsize=(6.4, 7.6) if narrow else (10, 6.8), sharex=True)
        fig.subplots_adjust(top=.8, bottom=.18, left=.13 if narrow else .09, right=.97, hspace=.55)
        fig.suptitle("Dividend information and cash have different clocks", x=.13 if narrow else .09, y=.97, ha="left", fontsize=12 if narrow else 14)
        fig.text(.13 if narrow else .09, .92, "Synthetic USD dividend fixture | Actual native artifacts", fontsize=10.5)
        fig.text(.13 if narrow else .09, .88, "Technical evidence only; no investment performance claim", fontsize=10)
        axes[0].plot(x, display.known_payment_gross, marker="o", drawstyle="steps-post", color="#333333" if gray else "#3267AA", label="Payment notice known", linewidth=1.8)
        axes[0].plot(x, display.late_notice_zero, marker="s", linestyle="--", drawstyle="steps-post", color="#999999" if gray else "#B36B2E", label="Late payment notice: zero until known", linewidth=1.8)
        axes[0].set_ylim(-5, 100)
        axes[0].set_ylabel("Dividend valuation (HKD)")
        axes[0].set_title("A. Estimate first; final conversion only when observed", loc="left", fontsize=10.5)
        axes[0].legend(frameon=False, loc="upper left", fontsize=8.5 if narrow else 9)
        axes[1].step(x, display.native_second_asset_shares, where="post", color="#424242" if gray else "#22805C", linewidth=2)
        axes[1].plot(x, display.native_second_asset_shares, "o", color="#424242" if gray else "#22805C", markersize=4)
        axes[1].set_ylim(-1, 23)
        axes[1].set_ylabel("Second asset shares held")
        axes[1].set_title("B. Paid dividend funds 7 shares before sale cash matures", loc="left", fontsize=10.5)
        axes[1].set_xlabel("Native fixture session (2025-01)")
        labels = [d.strftime("%d") for d in display.index]
        axes[1].set_xticks(x, labels)
        event_labels = []
        for day, short in [("2025-01-09", "Jan09: final FX usable"), ("2025-01-10", "Jan10: issuer pay date"), ("2025-01-13", "Jan13: paid HKD usable"), ("2025-01-15", "Jan15: sale proceeds usable")]:
            i = display.index.get_loc(day)
            for ax in axes:
                ax.axvline(i, color="#A4A9AF", linewidth=.8, linestyle=":")
            event_labels.append(Line2D([0], [0], color="#A4A9AF", linestyle=":", linewidth=.8, label=short))
        axes[1].legend(handles=event_labels, frameon=False, loc="upper left", fontsize=8.5)
        for ax in axes:
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", color="#E4E7EA", linewidth=.6)
            ax.set_xlim(-.2, len(x)-.8)
        fig.text(.13 if narrow else .09, .055, "Final value is HKD 73.8 after explicit 10% fixture withholding.\nAfter payment the carried valuation is cash, not an extra receivable.\nIssuer-date/lagged-FX research assumptions; not broker receipt proof.", fontsize=8.5)
        path = HERE / ("native_dividend_clocks" + ("" if variant == "normal" else "_" + variant) + ".png")
        fig.savefig(path, dpi=150, facecolor="white")
        if variant == "normal":
            fig.savefig(HERE / "native_dividend_clocks.svg", facecolor="white")
        plt.close(fig)
        exports.append(str(path))
    save(HERE / "chart_sources.json", {"native_sources_sha256": sources, "row_file_sha256": sha(HERE / "clock_chart_rows.csv"),
        "all_13_fixture_rows_exported": True, "display_window": "2025-01-03 to 2025-01-15; excludes initial Jan2 and terminal Jan20 for clock detail",
        "not_investment_returns": True, "exports": exports})
    print("Rendered native technical clock figure, normal/narrow/grayscale")


if __name__ == "__main__":
    main()
