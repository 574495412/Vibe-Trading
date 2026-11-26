"""Read-only checkpoint verification."""
from common import HERE, read, sha


def main():
    completed = read(HERE / "completion.json")
    for path,digest in completed["files"].items():
        assert sha(HERE / path)==digest,path
    for path,digest in completed["immutable_references"].items():
        assert sha(path)==digest,path
    assert completed["checkpoint_complete"] and not completed["broader_goal_complete"]
    assert completed["actual_factor_analysis_calls"]==completed["actual_native_strategy_accounts"]==0
    assert not completed["production_eligible"]
    print("VERIFIED",len(completed["files"]),"files",len(completed["immutable_references"]),"immutable references; full goal incomplete")


if __name__=="__main__":main()
