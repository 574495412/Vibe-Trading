"""Primary-source crosswalk for23 publisher leads; preserve lifecycle limits."""
from prepare import HERE, STUDIES, read, freeze, sha


def main():
    protocol = read(HERE / "protocol.json")
    links_path = STUDIES / "broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json"
    links = read(links_path)["members"]
    terminal_path = STUDIES / "us_pre2021_terminal_events_20261111_v1/event_book.json"
    terminal = {r["symbol"]: r for r in read(terminal_path)["events"]}
    sources = {r["name"]: r for r in read(HERE / "source_receipts.json")}
    refs = {str(links_path): sha(links_path), str(terminal_path): sha(terminal_path)}
    def add(path, digest=None):
        path = str(path)
        value = sha(path)
        assert digest is None or value == digest, path
        refs[path] = value
        return dict(path=path, sha256=value)
    checked = {}
    for name, terms in {
        "BK_BNY": ["May 21, 2026", '"BK" to "BNY"', "common stock"],
        "MMC_MRSH": ["January 14, 2026", "CUSIP", "unchanged"],
        "GPS_GAP": ["August 22, 2024", "common shares"],
        "RE_EG": ["July 10, 2023", "Everest Re Group"],
        "PEAK_DOC_completion": ["March 4, 2024", "0.674", "Physicians"],
        "EQR_VMRK_legal_structure": ["2.793", "legal acquirer", "accounting acquirer"],
        "EQR_VMRK_completion": ["August 18, 2026", "AvalonBay", "Equity Residential"],
    }.items():
        source = sources[name]
        assert source["status"] == 200
        add(source["path"], source["sha256"])
        add(source["text_path"], source["text_sha256"])
        text = open(source["text_path"]).read()
        assert all(term.lower() in text.lower() for term in terms), name
        checked[name] = source
    old_aliases_path = STUDIES / "broad_universe_source_audit_20261105_v1/identity_exception_capture.json"
    old_aliases = read(old_aliases_path)["sources"]
    continuity = STUDIES / "us_pre2021_security_continuity_20261111_v1/identity_review.json"
    prior_relations = {r["anchor"]: r for r in read(continuity)["relations"]}
    add(continuity)
    parent_receipts_path = STUDIES / "us_pre2021_terminal_events_20261111_v1/runtime/parent_aliases_v1/receipts.json"
    parent_receipts = read(parent_receipts_path)
    add(parent_receipts_path)
    rows = []
    for symbol, spec in protocol["mapping"].items():
        if spec["mapping_kind"] == "exact_publisher_label":
            continue
        covers = [(s, r) for s, r in links.items() if r.get("issuer_cik") == spec["anchor_cik"]]
        class_evidence = []
        for security, record in covers:
            assert record["status"] == "HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED"
            for match in record["matches"]:
                path = match.get("source_file", match.get("path"))
                class_evidence.append(dict(**add(path, match["source_sha256"]),
                    historical_cover_symbol=security, title=match["security_table_row_text"]))
        additional = []
        kind = "same_issuer_ticker_rename_lead"
        limit = "Historic price path still requires unit, dividend and vintage review"
        if symbol in {"BF.B", "BRK.B"}:
            kind = "explicit_class_B_punctuation"
            assert class_evidence and any("Class B" in r["title"] for r in class_evidence)
        elif symbol in {"ABC", "FLT", "PKI"}:
            key = {"ABC": "ABC_COR_rename", "FLT": "FLT_CPAY_rename", "PKI": "PKI_RVTY_rename"}[symbol]
            receipt = old_aliases[key]
            assert receipt["http_status"] == 200
            path = STUDIES / "broad_universe_source_audit_20261105_v1/identity_exception_sources" / (key + ".html")
            additional.append(add(path, receipt["sha256"]))
        elif symbol in prior_relations:
            relation = prior_relations[symbol]
            assert relation["issuer_cik"] == spec["anchor_cik"]
            additional.append(add(continuity))
        elif symbol in {"COG", "LB", "FBHS"}:
            event = terminal[symbol]
            additional.append(add(event["source_file"], event["source_sha256"]))
            kind = "retained_parent_rename_with_distribution" if symbol in {"LB", "FBHS"} else "retained_issuer_business_combination_rename"
            limit = "Retained parent identity does not discharge separately valued child or ordinary cash rights"
            if not class_evidence:
                class_evidence.append(dict(**additional[-1], historical_cover_symbol=symbol,
                    title="Original completion filing; source cover and retained-parent terms require manual class interpretation"))
        elif symbol in {"BK", "MMC", "GPS", "RE", "PEAK", "EQR"}:
            key = {"BK": "BK_BNY", "MMC": "MMC_MRSH", "GPS": "GPS_GAP", "RE": "RE_EG", "PEAK": "PEAK_DOC_completion", "EQR": "EQR_VMRK_legal_structure"}[symbol]
            source = checked[key]
            additional.append(add(source["path"], source["sha256"]))
            if symbol == "GPS":
                receipt = read(HERE / "runtime/primary_sources/GPS_2022_10K.receipt.json")
                assert receipt["status"] == 200
                text = open(receipt["text_path"]).read()
                assert "Common Stock, $0.05 par value" in text and "GPS" in text and "0000039911" in text
                class_evidence.append(dict(**add(receipt["path"], receipt["sha256"]),
                    historical_cover_symbol="GPS", title="Common Stock, $0.05 par value; GPS; NYSE; CIK39911"))
            if symbol == "PEAK":
                limit = "DOC label here backcasts Healthpeak/PEAK; 0.674 is Physicians conversion, not a multiplier for old PEAK shares"
            if symbol == "EQR":
                limit = "EQR is legal survivor; AVB accounting-acquirer financial history is not EQR price history; 2.793 applies to old AVB shares"
        elif symbol in {"HFC", "DISCA", "INFO"}:
            event = terminal[symbol]
            additional.append(add(event["source_file"], event["source_sha256"]))
            if not class_evidence:
                class_evidence.append(dict(**additional[-1], historical_cover_symbol=symbol,
                    title="Original completion filing with original issuer CIK; legal terms and security cover retained"))
            kind = {"HFC": "different_issuer_one_to_one_successor", "DISCA": "series_A_common_reclassification", "INFO": "closed_original_issuer_dated_publisher_label"}[symbol]
            limit = "No continuation as eligible original member after original security termination; native entitlement and pending-sale policy applies"
            if symbol == "INFO":
                assert spec["label"] == "INFO-202203"
                limit += "; never use the current bare INFO issuer"
        elif symbol == "VIAC":
            kind = "historical_class_B_chain_under_later_publisher_label"
            limit = "2019-2022 CBS/VIAC/PARA class B only; later SKYD label does not establish issuer/class continuity across2025 merger"
        else:
            raise AssertionError(symbol)
        assert class_evidence and additional or symbol in {"BF.B", "BRK.B", "VIAC"}
        rows.append(dict(symbol=symbol, publisher_label=spec["label"], anchor_cik=spec["anchor_cik"],
            relation=kind, primary_class_evidence=class_evidence, additional_primary_evidence=additional,
            limitation=limit, full_period_price_identity_certified=False,
            source_vintage_certified=False, total_return_or_account_admitted=False))
    assert len(rows) == 23 and all(r["primary_class_evidence"] for r in rows)
    freeze(HERE / "identity_crosswalk.json", dict(rows=rows, source_crosswalks=23,
        mappings_not_collapsed_to_same_share_aliases=True, future_renames_not_historical_alpha_inputs=True,
        legal_and_class_review_is_not_automated_prose_certification=True, full_input_admission=False))
    freeze(HERE / "identity_source_references.json", refs)
    print("PRIMARY_CROSSWALK23; mergers/classes/spinoffs remain explicit; no full-price or return admission")


if __name__ == "__main__":
    main()
