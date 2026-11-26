"""Admit exactly three recovered source records without changing a signal rule."""
from collections import Counter
from datetime import datetime, timezone
from copy import deepcopy

import pandas as pd

from common import HERE, read, save, sha


def main():
    old = HERE.parent / "hk_cashflow_inputs_native_20261111_v1"
    assert not (HERE / "factor_protocol.json").exists()
    seal = read(old / "completion.json")
    for name, digest in seal["sha256"].items():
        assert sha(old / name) == digest, name
    annual = read(old / "admitted_statements.json")
    supplemental = read(old / "supplemental_admissions.json")
    assert supplemental["original_frozen_statement_sha256"] == sha(old / "admitted_statements.json")
    assert not supplemental["current_frozen_accounts_used_these_rows"]
    recovered = {(r["symbol"], r["fiscal_year"]): r for r in supplemental["rows"]}
    assert set(recovered) == {("0002.HK", 2019), ("0003.HK", 2019), ("0003.HK", 2020)}
    changes = []
    for index, row in enumerate(annual["rows"]):
        key = row["symbol"], row["fiscal_year"]
        if key not in recovered:
            assert row["status"] == "admitted_issuer_year"
            continue
        assert row["status"] == "unknown"
        replacement = deepcopy(recovered[key])
        replacement["status"] = "admitted_issuer_year"
        clocks = [pd.Timestamp(replacement[k]["release_utc"]) for k in ("annual_publication", "share_publication")]
        assert pd.Timestamp(replacement["available_at"]) == max(clocks) + pd.Timedelta(hours=1)
        assert replacement["ordinary_shares"]["issued_ordinary_shares"] > 0
        annual["rows"][index] = replacement
        changes.append(dict(symbol=key[0], fiscal_year=key[1], previous_status="unknown",
                            annual_sha256=replacement["annual_sha256"],
                            share_sha256=replacement["share_sha256"]))
    assert len(annual["rows"]) == 70
    assert len({(r["symbol"], r["fiscal_year"]) for r in annual["rows"]}) == 70
    assert all(n == 7 for n in Counter(r["symbol"] for r in annual["rows"]).values())
    annual["counts"] = dict(admitted=70, **dict(Counter(r["cashflow"]["capex_scope"] for r in annual["rows"])))
    annual["amendment"] = dict(source_completion_sha256=sha(old / "completion.json"),
        supplemental_sha256=sha(old / "supplemental_admissions.json"), replaced_unknowns=changes,
        new_factor=False, independent_oos=False, original_results_preserved=True)
    (HERE / "protocol.json").write_bytes((old / "protocol.json").read_bytes())
    save(HERE / "admitted_statements.json", annual)
    protocol = read(old / "factor_protocol.json")
    original_rules = deepcopy(protocol)
    protocol["frozen_at"] = datetime.now(timezone.utc).isoformat()
    protocol["sources"]["admitted_annual"] = dict(path=str(HERE / "admitted_statements.json"),
                                                sha256=sha(HERE / "admitted_statements.json"))
    protocol["completion_amendment"] = dict(changes=changes,
        original_protocol_sha256=sha(old / "factor_protocol.json"),
        old_source_seal_sha256=sha(old / "completion.json"),
        purpose="Complete the original ten-issuer input grid; preserve every original economic rule.",
        post_original_outcomes=True, independent_oos=False)
    for key in original_rules:
        if key not in ("sources", "frozen_at"):
            assert original_rules[key] == protocol[key]
    save(HERE / "factor_protocol.json", protocol)
    save(HERE / "admission_audit.json", dict(source_files_verified=len(seal["sha256"]),
        original_admitted=67, completed_admitted=70, only_changes=changes,
        all_other_source_records_unchanged=True, freeze_before_new_results=True))
    print("FROZEN_COMPLETION", sha(HERE / "factor_protocol.json"), flush=True)


if __name__ == "__main__":
    main()
