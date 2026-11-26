"""Plot audited publication lags, never estimated profit effects."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from common import HERE, read, save, sha


def main():
    facts = [r for r in read(HERE / "bank_event_facts.json") if r["final_amount_not_usable_at_ex_open"]]
    data = pd.DataFrame([{"symbol": r["symbol"], "ex_date": r["ex_date"],
        "final_publication_date": r["final_amount_known_date"],
        "calendar_days_after_ex": r["calendar_days_final_published_after_ex"],
        "issuer_payment_date": r["pay_date"], "source_urls": " | ".join(s["url"] for s in r["sources"])} for r in facts])
    csv = HERE / "publication_lag_rows.csv"
    data.to_csv(csv, index=False)
    outputs = []
    for variant, size in [("normal", (10, 5)), ("narrow", (6, 6.2)), ("grayscale", (10, 5))]:
        fig, ax = plt.subplots(figsize=size)
        color = "#4B5563" if variant == "grayscale" else "#267A89"
        y = range(len(data))
        ax.barh(y, data.calendar_days_after_ex, color=color, height=.56)
        ax.set_yticks(list(y), [f"{r.symbol}  |  ex {r.ex_date}" for r in data.itertuples()])
        for i, value in enumerate(data.calendar_days_after_ex):
            ax.text(value + .25, i, f"{value} days", va="center", fontsize=10)
        ax.invert_yaxis()
        ax.set_xlim(0, 16.5)
        ax.set_xticks([0, 3, 6, 9, 12, 15])
        ax.set_xlabel("Calendar days from ex-date to final HKD publication", fontsize=10)
        ax.xaxis.grid(True, alpha=.18)
        ax.set_axisbelow(True)
        for edge in ["top", "right", "left"]:
            ax.spines[edge].set_visible(False)
        ax.tick_params(axis="y", length=0, labelsize=10)
        if variant == "narrow":
            title = "Six bank dividends used a final HKD\namount before its publication"
            subtitle = "Publication lag only; no estimated return effect."
            fig.subplots_adjust(left=.45, right=.96, top=.78, bottom=.18)
        else:
            title = "Six bank dividends used a final HKD amount before its publication"
            subtitle = "Old native feature inputs; publication lag only, not cash received or a return impact."
            fig.subplots_adjust(left=.28, right=.97, top=.78, bottom=.20)
        fig.text(.04, .95, title, fontsize=13, weight="bold", va="top")
        fig.text(.04, .84 if variant == "narrow" else .875, subtitle, fontsize=9, va="top")
        fig.text(.04, .055, "Sources: issuer/HKEX notices; 33 bank events checked.\n48 relevant source pages visually reviewed. No corrected strategy account run.", fontsize=8)
        suffix = "" if variant == "normal" else "_" + variant
        output = HERE / ("bank_publication_lags" + suffix + ".png")
        fig.savefig(output, dpi=160)
        outputs.append({"variant": variant, "path": str(output), "sha256": sha(output)})
        if variant == "normal":
            fig.savefig(HERE / "bank_publication_lags.svg")
        plt.close(fig)
    save(HERE / "chart_sources.json", {"facts_sha256": sha(HERE / "bank_event_facts.json"),
        "csv_sha256": sha(csv), "outputs": outputs, "claim": "Six final-amount publication lags only; no P&L attribution"})


if __name__ == "__main__":
    main()
