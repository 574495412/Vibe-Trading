"""Reconcile a contemporaneous pre-2021 snapshot; inventory missing inputs only."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json

import pandas as pd

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "broad_universe_source_audit_20261105_v1"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def main():
    protocol = read(HERE / "protocol.json")
    source = HERE / "runtime/sources/sp500.csv"
    assert sha(source) == protocol["original_snapshot_sha256"]
    receipt = read(HERE / "source_receipt.json")
    assert pd.Timestamp(receipt["github_commit_time"]) < pd.Timestamp("2021-01-01", tz="UTC")
    announcement = read(HERE / "index_change_source.json")
    assert sha(announcement["path"]) == protocol["patch_source_sha256"]
    assert announcement["addition"] == "TSLA" and announcement["deletion"] == "AIV"
    assert announcement["declared_publication_date"] < announcement["effective_before_open"] < "2021-01-01"
    original = pd.read_csv(source, dtype=str).fillna("")
    assert len(original) == 505 and original.Symbol.is_unique and "TSLA" not in set(original.Symbol)
    assert "AIV" in set(original.Symbol)
    rows = original.loc[original.Symbol.ne("AIV")].copy()
    # The provider's membership announcement supplies no CIK; do not invent one
    # from later metadata. The pending lead is retained separately below.
    tesla = {name: "" for name in rows.columns}
    tesla.update(Symbol="TSLA", Security="Tesla", **{"GICS Sector":"Consumer Discretionary", "Date first added":"2020-12-21"})
    rows = pd.concat([rows, pd.DataFrame([tesla])], ignore_index=True).sort_values("Symbol")
    assert len(rows) == rows.Symbol.nunique() == 505
    history_path = OLD / "S&P 500 Historical Components & Changes (Updated).csv"
    history = pd.read_csv(history_path)
    target = history.loc[history.date.le(protocol["anchor"])].iloc[-1]
    assert target.date == "2020-12-21" and set(target.tickers.split(",")) == set(rows.Symbol)
    # The reconstructed same-repository history is a reconciliation control,
    # not independent authentication of every original constituent.
    native = HERE.parent / "high52_momentum_native_20261106_v1/inputs/US/total_return.csv"
    prices = pd.read_csv(native, index_col=0, parse_dates=True, float_precision="round_trip")
    newer_path = OLD / "historical_github_snapshot/sp500.csv"
    newer = pd.read_csv(newer_path, dtype=str).fillna("")
    by_cik = defaultdict(list)
    for item in newer.to_dict("records"):
        if item["CIK"].isdigit():
            by_cik[item["CIK"].zfill(10)].append(item["Symbol"])
    fields, shared_ciks = [], defaultdict(list)
    for row in rows.to_dict("records"):
        symbol = row["Symbol"]
        cik = row["CIK"].zfill(10) if row["CIK"].isdigit() else None
        if cik:
            shared_ciks[cik].append(symbol)
        label = symbol + ".US"
        known = label in prices
        evidence = prices.loc["2020-01-01":"2022-12-31",label] if known else None
        fields.append(dict(symbol=symbol, company=row["Security"], raw_source_cik=cik,
            source_cik_is_not_security_class_certification=True,
            sector=row["GICS Sector"], existing_exact_price_label=label if known else None,
            existing_source_observations=int(evidence.notna().sum()) if known else 0,
            existing_same_cik_2022_label_leads=by_cik.get(cik,[]) if cik else [],
            identity_class_action_admitted=False,
            source_kind="original_index_provider_change" if symbol=="TSLA" else "pre2021_git_snapshot"))
    coverage = dict(snapshot_securities=505, raw_issuer_cik_count=len(shared_ciks),
        missing_source_cik=[r["symbol"] for r in fields if r["raw_source_cik"] is None],
        shared_ciks_requiring_class_review={c:s for c,s in shared_ciks.items() if len(s)>1},
        exact_existing_price_labels=sum(r["existing_exact_price_label"] is not None for r in fields),
        missing_exact_existing_price_labels=[r for r in fields if r["existing_exact_price_label"] is None],
        source_contemporaneous_only_patch=dict(add="TSLA",delete="AIV",effective="2020-12-21"),
        matches_later_reconstruction=True, independent_membership_certified=False,
        financial_inputs_admitted=0, native_accounts_run=0,
        sources={str(p):sha(p) for p in (source,history_path,newer_path,native,
            HERE/"protocol.json",HERE/"source_receipt.json",HERE/"index_change_source.json")})
    save("members.json",dict(anchor=protocol["anchor"],rows=fields,source_membership_reconciled=True,
         complete_price_identity_action_contract=False))
    save("coverage.json",coverage)
    rows.to_csv(HERE / "snapshot_20201231.csv",index=False)
    print("PRE2021_UNIVERSE",len(fields),"exact price leads",coverage["exact_existing_price_labels"],
          "missing",len(coverage["missing_exact_existing_price_labels"]),flush=True)


if __name__ == "__main__":
    main()
