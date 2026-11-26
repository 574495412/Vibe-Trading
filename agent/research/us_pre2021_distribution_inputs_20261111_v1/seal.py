"""Seal a completed input/dependency checkpoint without completing research."""
from pathlib import Path
from common import HERE, PRIOR, read, freeze, sha


def main():
    evidence = read(HERE / "verification.json")
    assert evidence["conditional_matches"]==11 and evidence["known_parent_classes_by2020_anchor"]==11
    references = dict(read(HERE / "component_review_v4.json")["source_references"])
    references.update(read(HERE / "protocol.json")["owner_hashes"])
    for file in [PRIOR / "completion.json",PRIOR / "verification_v2.json",HERE.parent / "early_corporate_actions_native_20261111_v1/legacy_filing_inputs.py"]:
        references[str(file)] = sha(file)
    dependency = read(HERE / "dependency_review.json")
    references[dependency["price_source"]] = dependency["price_source_sha256"]
    for path,digest in references.items():
        assert sha(path)==digest,path
    files = {str(p.relative_to(HERE)):sha(p) for p in sorted(HERE.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.name!="completion.json"}
    freeze(HERE / "completion.json",dict(scope="Sourced distribution-input reconciliation and actual native factor dependency checks",
        checkpoint_complete=True,broader_goal_complete=False,files=files,immutable_references=references,evidence=evidence,
        actual_factor_analysis_calls=0,actual_native_strategy_accounts=0,orders_submitted=0,services_changed=0,production_eligible=False))
    print("SEALED",len(files),"files",len(references),"references; source-conditioned research continues")


if __name__=="__main__":main()
