"""Apply primary fractions to observed native quotes using the owning input API."""
from pathlib import Path
import re
import pandas as pd
import exchange_calendars as xcals
import yaml
from bs4 import BeautifulSoup
from backtest.loaders.equity_return_inputs import reviewed_event_return_components
from common import HERE, STUDIES, PRIOR, read, save, freeze, sha

CASES = {
    "BDX": ("EMBC",1,5,"BDX_terms","2022-04-01",["one share","five common shares"]),
    "DTE": ("DTM",1,2,"DTE_terms","2021-07-01",["one share","every two shares"]),
    "EXC": ("CEG",1,3,"EXC_terms","2022-02-02",["one share","every three shares"]),
    "FTV": ("VNT",2,5,"FTV_terms",None,["two shares","every five shares"]),
    "IBM": ("KD",1,5,"KD_cover",None,["one share","every five shares"]),
    "IP": ("SLVM",1,11,"IP_ratio",None,["one share","every 11 shares"]),
    "MRK": ("OGN",1,10,"MRK_terms",None,["one tenth of one share"]),
    "O": ("ONL",1,10,"O_terms",None,["one share","every ten shares"]),
    "PFE": ("VTRS",124079,1000000,"PFE_terms","2020-11-16",["approximately 0.124079"]),
    "T": ("WBD",241917,1000000,"T_terms",None,["0.241917","Exchange Ratio"]),
    "ZBH": ("ZIMV",1,10,"ZBH_terms","2022-03-01",["one share","every ten shares"]),
}


def main():
    out = HERE / "runtime/components_v4"
    out.mkdir(parents=True,exist_ok=False)
    sources = {r["name"]:r for r in read(HERE / "runtime/sources_v2/receipts.json")}
    for row in read(HERE / "runtime/extra_covers_v1/receipts.json"):
        sources[row["child"] + "_cover"] = row
    sources["IP_ratio"] = {**read(HERE / "ip_terms_receipt.json"), "status":"captured"}
    members = {r["symbol"]:r for r in read(STUDIES / "us_pre2021_universe_inputs_20261111_v1/members.json")["rows"]}
    parent_links = read(STUDIES / "broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json")["members"]
    historical_parents = {r["symbol"]:r for r in read(HERE / "runtime/parent_covers_v1/receipts.json")}
    bridge = read(PRIOR / "ir_native_input_review.json")["bridge_path"]
    parent_quotes = {r["symbol"][:-3]:r["path"] for r in yaml.safe_load(Path(bridge).read_text())["sources"]}
    children = {r["symbol"]:r["path"] for r in read(HERE / "runtime/child_quotes_v1/receipts.json") if r["status"] == "captured"}
    children.update({s:parent_quotes[s] for s in ["VNT","VTRS"]})
    roles = read(STUDIES / "us_pre2021_terminal_events_20261111_v1/cohort_extension.json")["source_roles"]
    children["WBD"] = next(r["source_path"] for r in roles if r["provider_symbol"] == "WBD")
    events = {r["symbol"]:r for r in read(HERE / "protocol.json")["events"] if r["review_priority"] == "current2020plus_history"}
    freeze(HERE / "component_plan_v4.json",dict(legal_terms={s:dict(child=v[0],numerator=v[1],denominator=v[2],source=v[3],publisher_date=v[4],check_phrases=v[5],
        quantity_precision="disclosed_approximately_six_decimals" if s=="PFE" else "stated_legal_fraction") for s,v in CASES.items()},
        compare_tolerance=1e-6, prior_publisher_quote_leads_seen=True, no_tuning_to_obtain_agreement=True,
        bridge_path=bridge,bridge_sha256=sha(bridge),as_of="2023-01-03T22:00:00Z",source_code_sha256=sha(__file__)))
    calendar = xcals.get_calendar("XNYS")
    sessions = calendar.sessions_in_range("2019-01-02","2023-01-10")
    raw_path = PRIOR / "runtime/release_subset.parquet"
    raw = pd.read_parquet(raw_path)
    references, legal, results, cases = {}, [], [], {}
    def pin(path,digest=None):
        actual = sha(path)
        assert digest is None or digest == actual,path
        references[str(path)] = actual
        return actual
    for symbol,(child,n,d,source_name,publisher_day,phrases) in CASES.items():
        row = dict(symbol=symbol,child=child,date=events[symbol]["date"],quantity_numerator=n,quantity_denominator=d)
        try:
            source, cover = sources[source_name], sources[child + "_cover"]
            assert source["status"] == cover["status"] == "captured"
            pin(source["path"],source["sha256"]);pin(cover["path"],cover["sha256"])
            source_text = Path(source["text_path"]).read_text()
            assert all(p.lower() in source_text.lower() for p in phrases),symbol
            cover_text = Path(cover["text_path"]).read_text()
            # Limit title extraction to the original common-share cover table.
            normalized = " ".join(cover_text.split())
            section = normalized[normalized.lower().index("title of"):]
            table = section[:section.lower().index("indicate by check")]
            assert child in table and re.search(r"\bcommon\s+stock\b",table,re.I),child
            title_match = re.search(r"(?:Common|common)\s+(?:Stock|stock).*?(?=\s+" + re.escape(child) + r"\b)",table)
            assert title_match,child
            child_class = title_match.group().strip()
            child_cik = cover.get("cik")
            assert child_cik and str(int(child_cik)).zfill(10) == child_cik
            identity_clock = pd.Timestamp(cover["SEC_filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
            if publisher_day:
                terms_clock = pd.Timestamp(publisher_day + " 23:59:59",tz="America/New_York") + pd.Timedelta(hours=1)
            elif source.get("SEC_filing"):
                terms_clock = pd.Timestamp(source["SEC_filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
            elif source["url"] == cover["url"]:
                terms_clock = pd.Timestamp(cover["SEC_filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
            elif symbol == "T":
                archived = read(HERE / "T_archive_receipt.json")
                pin(archived["path"],archived["sha256"])
                terms_clock = pd.Timestamp(archived["filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
            elif source_name == "IP_ratio":
                terms_clock = max(pd.Timestamp(source["SEC_acceptance"]) + pd.Timedelta(hours=1),identity_clock)
            else:
                # Known parent filing, exact accession from source URL. No
                # date-only fallback if its acceptance is unavailable.
                cik = members[symbol]["raw_source_cik"]
                index_path = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw" / cik / "submissions.json"
                data = read(index_path)["filings"]["recent"]
                match = re.search(r"\b(\d{10})-(\d{2})-(\d{6})\b",source["url"])
                if match:
                    accession = match.group()
                else:
                    digits = re.findall(r"/(\d{18})/",source["url"])[0]
                    accession = digits[:10] + "-" + digits[10:12] + "-" + digits[12:]
                k = data["accessionNumber"].index(accession)
                terms_clock = pd.Timestamp(data["acceptanceDateTime"][k]) + pd.Timedelta(hours=1)
                pin(index_path)
            parent = parent_links[symbol]
            assert parent["issuer_cik"] == members[symbol]["raw_source_cik"]
            historical_parent = historical_parents[symbol]
            assert historical_parent["status"] == "captured" and historical_parent["cik"] == parent["issuer_cik"]
            pin(historical_parent["path"],historical_parent["sha256"])
            for file,digest in historical_parent["index_sources"].items():
                pin(file,digest)
            parent_soup = BeautifulSoup(Path(historical_parent["path"]).read_bytes(),"html.parser")
            title_facts = [" ".join(t.get_text(" ",strip=True).split()) for t in parent_soup.find_all(lambda t:t.get("name","").lower()=="dei:security12btitle")]
            ordinary = list(dict.fromkeys(t for t in title_facts if re.search(r"\b(?:common|capital)\s+(?:stock|shares)\b",t,re.I)))
            assert len(ordinary)==1,(symbol,ordinary)
            parent_class = ordinary[0]
            parent_identity_clock = pd.Timestamp(historical_parent["SEC_filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
            assert parent_identity_clock <= pd.Timestamp("2020-12-31T21:00:00Z")
            identity_parent = dict(security_id=symbol + "_retained_common",issuer_cik=parent["issuer_cik"],share_class=parent_class,security_type="common_stock",quote_currency="USD")
            identity_child = dict(security_id=child + "_distributed_common",issuer_cik=child_cik,share_class=child_class,security_type="common_stock",quote_currency="USD")
            def quote(identity,path,date,identity_known):
                return dict(**identity,source_path=path,source_sha256=pin(path),date=date,
                    known_at=max(pd.Timestamp(date).tz_localize("America/New_York") + pd.Timedelta(hours=17),identity_known).isoformat(),
                    price_basis="reviewed_nominal_candidate",unit_review_source="Dated original issuer/class and native source quote; adjustment units remain conditional")
            day = row["date"]
            previous = str(calendar.previous_session(day).date())
            known = max(terms_clock,identity_clock)
            event = dict(event_id=symbol + "_source_distribution_" + day,kind="distribution",date=day,previous_session=previous,
                previous_security_id=identity_parent["security_id"],source_path=source["path"],source_sha256=source["sha256"],legal_ratio_source=source["url"],
                legal_terms_reviewed=True,terms_known_at=known.isoformat(),
                quantity_precision="disclosed_approximately_six_decimals" if symbol=="PFE" else "stated_legal_fraction",
                legs=[dict(**identity_parent,quantity_numerator=1,quantity_denominator=1),dict(**identity_child,quantity_numerator=n,quantity_denominator=d)])
            base = raw.loc[raw.ticker.eq(symbol)].set_index("date")
            assert base.at[pd.Timestamp(day),"dividends"] == 0.
            zero = dict(status="reviewed",amount_per_previous_share=0.,currency="USD",source_path=str(raw_path),source_sha256=pin(raw_path),
                known_at=(pd.Timestamp(day).tz_localize("America/New_York") + pd.Timedelta(hours=17)).isoformat(),model="Explicit publisher zero, not independent absence certification")
            fixed_cash = dict(status="reviewed",amount_per_previous_share=0.,currency="USD",source_path=source["path"],source_sha256=source["sha256"],
                known_at=known.isoformat(),model="Stock economic right; company-to-company cash and fractional cash-in-lieu excluded")
            inputs = dict(previous_quote=quote(identity_parent,parent_quotes[symbol],previous,parent_identity_clock),
                end_quotes={identity_parent["security_id"]:quote(identity_parent,parent_quotes[symbol],day,parent_identity_clock),
                    identity_child["security_id"]:quote(identity_child,children[child],day,identity_clock)},
                ordinary_cash=zero,cash_consideration=fixed_cash,sessions=sessions,as_of="2023-01-03T22:00:00Z")
            cases[symbol] = dict(event=event,inputs={k:v for k,v in inputs.items() if k!="sessions"},identity_source=cover)
            conditional = reviewed_event_return_components(event,**inputs)
            strict = reviewed_event_return_components(event,**{**inputs,"ordinary_cash":dict(status="unknown")})
            historical = reviewed_event_return_components(event,**{**inputs,"as_of":pd.Timestamp(conditional["known_at"])-pd.Timedelta(nanoseconds=1)})
            assert strict["gross_security_return"] is None and historical["gross_security_return"] is None
            published = float(base.at[pd.Timestamp(day),"adj_close"] / base.at[pd.Timestamp(previous),"adj_close"] - 1)
            difference = conditional["gross_security_return"] - published
            cases[symbol].update(conditional_result=conditional,strict_result=strict,historical_asof_result=historical)
            row.update(status="conditional_evaluated",conditional_gross_return=conditional["gross_security_return"],publisher_adjusted_growth=published,
                difference=difference,within_frozen_tolerance=abs(difference)<1e-6,strict_gross_return=None,
                source_clock=conditional["known_at"],source_quantity_precision=event["quantity_precision"],
                cash_absence_certified=False,source_units_certified=False)
            legal.append(dict(symbol=symbol,child=child,ratio=[n,d],source_path=source["path"],source_sha256=source["sha256"],
                source_clock=known.isoformat(),child_class=child_class,child_cik=child_cik,quantity_precision=event["quantity_precision"],
                parent_class=parent_class,parent_class_source=historical_parent["path"],parent_class_known_at=parent_identity_clock.isoformat()))
        except Exception as error:
            row.update(status="failure_retained",error=repr(error))
        results.append(row)
        save(out / "results.json",results);save(out / "cases.json",cases)
        print(symbol,row["status"],row.get("within_frozen_tolerance"),flush=True)
    freeze(HERE / "component_review_v4.json",dict(results=results,legal_terms=legal,source_references=references,
        expected_events=11,native_component_calls=sum(r["status"]=="conditional_evaluated" for r in results)*3,
        failures=sum(r["status"]!="conditional_evaluated" for r in results),
        matched_conditional_returns=sum(r.get("within_frozen_tolerance",False) for r in results),
        strict_complete_returns=0,full_return_panel_admitted=False,factor_analysis_calls=0,native_strategy_accounts=0,production_eligible=False))


if __name__ == "__main__":
    main()
