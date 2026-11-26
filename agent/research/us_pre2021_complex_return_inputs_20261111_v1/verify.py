"""Verify immutable bytes and real completion scope without running providers."""
from common import HERE,read,sha


def main():
    seal=read(HERE/"completion.json")
    for p,digest in seal["sha256"].items():assert sha(HERE/p)==digest,p
    for p,digest in seal["external_immutable_references_sha256"].items():assert sha(p)==digest,p
    for row in read(HERE/"protocol.json")["owner_sources_before"].values():assert sha(row["archive"])==row["sha256"]
    assert seal["factor_analysis_calls"]==seal["actual_native_strategy_accounts"]==seal["actual_new_benches"]==0
    assert not seal["total_return_panel_ready"] and not seal["production_eligible"]
    assert all(c["strict_result"]["gross_security_return"] is None for c in read(HERE/"runtime/event_inputs_v2/cases.json").values())
    print("VERIFIED_COMPLEX_RETURN_INPUTS",len(seal["sha256"]),"sealed files",len(seal["external_immutable_references_sha256"]),"immutable references")


if __name__=="__main__":main()
