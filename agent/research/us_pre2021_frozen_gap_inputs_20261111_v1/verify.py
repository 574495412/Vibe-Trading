"""Read-only sealed-byte and archived-owner verification, without source refresh."""
from common import HERE, read, sha


def main():
    seal=read(HERE/"completion.json")
    for p,digest in seal["sha256"].items():assert sha(HERE/p)==digest,p
    for p,digest in seal["external_immutable_references_sha256"].items():assert sha(p)==digest,p
    for r in read(HERE/"native_quote_plan.json")["owner_sources_before"].values():
        assert sha(r["archive"])==r["sha256"]
    owners={r["source"]:r for r in read(HERE/"runtime/owners_after/manifest.json")["owners"]}
    for path,digest in read(HERE/"native_yahoo_replay.json")["native_owner_sha256"].items():
        assert sha(owners[path]["archive"])==digest
    assert seal["actual_new_benches"]==seal["actual_native_strategy_accounts"]==0
    assert seal["full_strategy_universe_ready"] is False
    print("VERIFIED_FROZEN_GAP_INPUTS",len(seal["sha256"]),"files",len(seal["external_immutable_references_sha256"]),"immutable references")


if __name__=="__main__":main()
