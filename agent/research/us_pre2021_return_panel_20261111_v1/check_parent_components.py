"""Native gross-input reconciliation for two already frozen distributions."""
from pathlib import Path
from datetime import datetime, timezone
import requests
import pandas as pd
import exchange_calendars as xcals
from pypdf import PdfReader
from bs4 import BeautifulSoup
import yaml
from backtest.loaders.equity_return_inputs import reviewed_event_return_components
from prepare import HERE, STUDIES, read, freeze, sha


def main():
    folder = HERE / "runtime/parent_components_v2"
    folder.mkdir(parents=True, exist_ok=False)
    jobs = {
        "VSCO": dict(url="https://www.sec.gov/Archives/edgar/data/1856437/000185643722000007/vsco-20220129.htm", cik="0001856437"),
        "MBC": dict(url="https://s201.q4cdn.com/943623151/files/doc_financials/2022/q4/5dd834c1-fcee-4c5b-947a-136c517b1d8f.pdf", cik="0001941365"),
    }
    freeze(HERE / "parent_component_plan.json", dict(documents=jobs, legal_ratios_source="Previously frozen terminal event book",
        prior_quote_comparison_seen=True, tolerance=1e-6, historical_identity_clock="Conservative current capture, not alleged2021/2022 availability",
        role="Input reconciliation only; preserve strict unknown cash and separate publisher-zero conditional gross returns"))
    captures = {}
    for child, job in jobs.items():
        response = requests.get(job["url"], headers={"User-Agent": "Vibe-Trading public academic research research@example.com"}, timeout=(15, 45))
        path = folder / (child + (".pdf" if job["url"].endswith("pdf") else ".html"))
        path.write_bytes(response.content)
        receipt = dict(**job, path=str(path), sha256=sha(path), status=response.status_code,
            captured_at_utc=datetime.now(timezone.utc).isoformat())
        freeze(folder / (child + ".receipt.json"), receipt)
        assert response.status_code == 200
        text = (" ".join(" ".join(page.extract_text().split()) for page in PdfReader(path).pages)
            if path.suffix == ".pdf" else " ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split()))
        assert child in text and "Common Stock" in text and "$0.01" in text
        path.with_suffix(".txt").write_text(text)
        captures[child] = receipt
    terminal = STUDIES / "us_pre2021_terminal_events_20261111_v1"
    book = {r["symbol"]: r for r in read(terminal / "event_book.json")["events"]}
    children = {r["provider_symbol"]: r for r in read(terminal / "cohort_extension.json")["source_roles"]}
    bridge = read(HERE / "ir_native_input_review.json")["bridge_path"]
    parent_paths = {r["symbol"][:-3]: r["path"] for r in yaml.safe_load(Path(bridge).read_text())["sources"]}
    raw = pd.read_parquet(HERE / "runtime/release_subset.parquet")
    cash_file = str(HERE / "runtime/release_subset.parquet")
    cal = xcals.get_calendar("XNYS")
    sessions = cal.sessions_in_range("2021-01-01", "2023-01-10")
    outputs, cases = [], {}
    for symbol, child, day, label in [("LB", "VSCO", "2021-08-03", "BBWI"), ("FBHS", "MBC", "2022-12-15", "FBIN")]:
        source = book[symbol]
        assert sha(source["source_file"]) == source["source_sha256"]
        child_path = children[child]["source_path"]
        assert sha(child_path) == children[child]["source_sha256"]
        # Identity is corroborated retrospectively by the captured original
        # child filing. Do not backdate that corroboration into a factor row.
        identity_known = pd.Timestamp(captures[child]["captured_at_utc"])
        as_of = max(pd.Timestamp.now(tz="UTC"), identity_known) + pd.Timedelta(seconds=1)
        def identity(name):
            parent = name == symbol
            return dict(security_id=name + "_original_common", issuer_cik=source["issuer_cik"] if parent else jobs[name]["cik"],
                share_class="Common Stock, $0.50 par value" if name == "LB" else "Common Stock, $0.01 par value",
                security_type="common_stock", quote_currency="USD")
        def quote(name, path, date):
            return dict(**identity(name), source_path=path, source_sha256=sha(path), date=date,
                known_at=max(identity_known, pd.Timestamp(date).tz_localize("America/New_York") + pd.Timedelta(hours=17)).isoformat(),
                price_basis="reviewed_nominal_candidate", unit_review_source="Unchanged dated native parent/child observations; original legal ratios")
        previous = str(cal.previous_session(day).date())
        ratio = source["ratio_exact"]
        event = dict(event_id=symbol + "_reviewed_distribution", kind="distribution", date=day, previous_session=previous,
            previous_security_id=identity(symbol)["security_id"], source_path=source["source_file"], source_sha256=source["source_sha256"],
            legal_ratio_source=source["source"], legal_terms_reviewed=True, terms_known_at=source["SEC_available_at_plus1h"],
            legs=[dict(**identity(symbol), quantity_numerator=1, quantity_denominator=1),
                dict(**identity(child), quantity_numerator=ratio["numerator"], quantity_denominator=ratio["denominator"])])
        cash = dict(status="reviewed", amount_per_previous_share=0., currency="USD", source_path=source["source_file"],
            source_sha256=source["source_sha256"], known_at=source["SEC_available_at_plus1h"],
            model="Pure-stock economic feature right; not fractional cash-in-lieu")
        g = raw.loc[raw.ticker.eq(label)].set_index("date")
        assert g.at[pd.Timestamp(day), "dividends"] == 0.
        zero = dict(status="reviewed", amount_per_previous_share=0., currency="USD", source_path=cash_file,
            source_sha256=sha(cash_file), known_at=identity_known.isoformat(), model="Explicit publisher zero, absence not independently certified")
        inputs = dict(previous_quote=quote(symbol, parent_paths[symbol], previous),
            end_quotes={identity(symbol)["security_id"]: quote(symbol, parent_paths[symbol], day),
                identity(child)["security_id"]: quote(child, child_path, day)}, cash_consideration=cash, sessions=sessions, as_of=as_of)
        strict = reviewed_event_return_components(event, ordinary_cash=dict(status="unknown"), **inputs)
        conditional = reviewed_event_return_components(event, ordinary_cash=zero, **inputs)
        unavailable = reviewed_event_return_components(event, ordinary_cash=zero, **{**inputs, "as_of": day + "T23:59:59Z"})
        assert strict["gross_security_return"] is None and unavailable["gross_security_return"] is None
        published = float(g.at[pd.Timestamp(day), "adj_close"] / g.at[pd.Timestamp(previous), "adj_close"] - 1)
        error = conditional["gross_security_return"] - published
        assert abs(error) < 1e-6
        cases[symbol] = dict(event=event, inputs={k:v for k,v in inputs.items() if k != "sessions"}, ordinary_publisher_zero=zero,
            strict_result=strict, conditional_result=conditional, historical_asof_rejection=unavailable)
        outputs.append(dict(symbol=symbol, child=child, event_date=day, source_ratio=ratio,
            strict_gross_return=None, conditional_gross_return=conditional["gross_security_return"],
            published_adjusted_growth=published, difference=error, primary_cash_absence_certified=False,
            identity_source_clock_is_retrospective=True, historical_asof_rejected=True, factor_or_strategy_result=False))
    # Pandas timestamps are represented explicitly; no market inputs altered.
    serializable = {s:{**v, "inputs":{**v["inputs"], "as_of":v["inputs"]["as_of"].isoformat()}} for s,v in cases.items()}
    freeze(folder / "cases.json", serializable)
    freeze(HERE / "parent_component_review.json", dict(rows=outputs, native_component_calls=6, cases_path=str(folder / "cases.json"),
        strict_complete_returns=0, conditional_publisher_zero_returns=2, historical_asof_rejections=2,
        factor_analysis_calls=0, actual_native_accounts=0, production_eligible=False))
    print("NATIVE_COMPONENTS6 calls; LB/FBHS published growth matches conditional stock rights; strict cash remains unknown")


if __name__ == "__main__":
    main()
