"""Request complete alternate frames for observed gaps, not future performance."""
from datetime import datetime, timezone

from capture_quotes import HERE, read, save, sha, LongbridgeLoader


def main():
    review = read(HERE / "cohort_review.json")
    profiles = read(review["profiles_path"])
    targets = sorted(r["symbol"] for r in profiles if r["provider"].startswith("Sina")
                     and (r["missing_prefix"] or r["missing_interior"] or r["invalid_ohlc_dates"]))
    out = HERE / "runtime/window_gap_quotes_v1"
    out.mkdir(exist_ok=False)
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(), symbols=targets,
        start="2019-01-01", end="2022-12-31", provider="Native LongbridgeLoader NoAdjust",
        selection="Observed source missing prefix/interior or invalid OHLC; not any factor or strategy result",
        primary_profiles_sha256=sha(review["profiles_path"]), quote_only=True,
        full_frames_only=True, no_primary_source_replaced=True, native_account_admitted=False))
    loader, receipts = LongbridgeLoader(), []
    for symbol in targets:
        row = dict(symbol=symbol)
        try:
            frame = loader.fetch([symbol + ".US"], "2019-01-01", "2022-12-31", interval="1D").get(symbol + ".US")
            if frame is None or frame.empty:
                raise ValueError("No provider history")
            path = out / (symbol + ".csv")
            frame.to_csv(path, index_label="date")
            row.update(status="captured", path=str(path), sha256=sha(path), rows=len(frame),
                       first=str(frame.index[0].date()), last=str(frame.index[-1].date()))
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print("WINDOW_GAP_QUOTES", len(receipts), len(targets), symbol, row["status"], flush=True)


if __name__ == "__main__":
    main()
