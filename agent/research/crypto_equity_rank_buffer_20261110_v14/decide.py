"""Keep campaign, monthly and full research criteria separate and inspectable."""

from common import HERE, read, save


def compare(candidate, base, known):
    tag = {k: candidate[k] for k in ["market", "window", "cost", "claim"]}
    if not candidate["complete"] or not base["complete"]:
        return tag | {"status": "UNKNOWN", "campaign_status": "UNKNOWN", "monthly_status": "UNKNOWN"}
    a = candidate["campaign_audit"]["stats"]
    b = base["campaign_audit"]["stats"]
    evidence = all(
        x["campaign_evidence_complete"] == 1
        and x["open_campaign_count"] == 0
        and x["campaign_unclassified_trade_count"] == 0
        and x["closed_campaign_count"] > 0
        for x in [a, b]
    )
    matching = [
        x for x in known if x["complete"] and all(x[k] == candidate[k] for k in ["market", "window", "cost", "claim"])
    ]
    market = [x for x in matching if x["policy"] == "benchmark"]
    other = [x for x in matching if x["key"] != candidate.get("parent_key")]
    economic = {
        "positive_profit": candidate["absolute_profit"] > 0,
        "cagr_above_matched": candidate["calendar_cagr"] > base["calendar_cagr"],
        "profit_above_matched": candidate["absolute_profit"] > base["absolute_profit"],
        "drawdown_at_most35pct": candidate["max_drawdown"] >= -0.35,
        "cagr_above_market": candidate["calendar_cagr"] > max(x["calendar_cagr"] for x in market),
        "cagr_above_other_known_candidates": candidate["calendar_cagr"] > max(x["calendar_cagr"] for x in other),
        "at_least24months": candidate["monthly_nav_win"]["all_months"] >= 24,
    }
    campaign_up = evidence and a["net_campaign_win_rate"] > b["net_campaign_win_rate"]
    month_up = candidate["monthly_nav_win"]["winning_months"] > base["monthly_nav_win"]["winning_months"]
    paired = (
        candidate["calendar_cagr"] > base["calendar_cagr"]
        and candidate["absolute_profit"] > base["absolute_profit"]
        and campaign_up
    )
    return tag | {
        "status": "COMPLETE",
        "economic_gates": economic,
        "campaign_evidence_complete": evidence,
        "campaign_status": "PASS" if all(economic.values()) and campaign_up else "REJECT" if evidence else "UNKNOWN",
        "monthly_status": "PASS" if all(economic.values()) and month_up else "REJECT",
        "pairwise_return_and_campaign_win": "PASS" if paired else "REJECT" if evidence else "UNKNOWN",
        "candidate_cagr": candidate["calendar_cagr"],
        "base_cagr": base["calendar_cagr"],
        "profit_delta": candidate["absolute_profit"] - base["absolute_profit"],
        "candidate_campaign_win": a["net_campaign_win_rate"],
        "base_campaign_win": b["net_campaign_win_rate"],
        "candidate_campaign_count": a["closed_campaign_count"],
        "base_campaign_count": b["closed_campaign_count"],
        "candidate_winning_months": candidate["monthly_nav_win"]["winning_months"],
        "base_winning_months": base["monthly_nav_win"]["winning_months"],
        "months": candidate["monthly_nav_win"]["all_months"],
    }


def summarize(cases):
    def all_cases(field):
        return (
            "HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING"
            if all(x[field] == "PASS" for x in cases)
            else "REJECT_KNOWN_NECESSARY_GATE"
            if any(x[field] == "REJECT" for x in cases)
            else "UNKNOWN"
        )

    return {
        "campaign_gate": all_cases("campaign_status"),
        "monthly_gate": all_cases("monthly_status"),
        "paired_improvement_cases": sum(x.get("pairwise_return_and_campaign_win") == "PASS" for x in cases),
        "cases": cases,
        "independent_oos": False,
        "deployment_qualified": False,
    }



def main():
    p = read(HERE / "protocol.json")
    result = read(HERE / "results.json")
    rows = result["accounts"]
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    groups = []
    component = []
    for method in ["buffer", "combined"]:
        cases = []
        for window in p["windows"]["HK"]:
            for cost in p["costs"]:
                for claim in p["claim_cases"]:
                    candidate = by["HK", window, method, cost, claim]
                    base = by["HK", window, "off", cost, claim]
                    cases.append(compare(candidate, base, p["known_candidates"]))
                    if method == "combined":
                        c = compare(candidate, by["HK", window, "feasible", cost, claim], p["known_candidates"])
                        component.append(c)
        groups.append({"market":"HK", "method":method, **summarize(cases)})
    save(HERE / "decisions.json", {"rank_buffer": groups, "combined_vs_feasible": summarize(component), "goal_achieved": False,
        "independent_oos": False, "old_rejections_preserved": True,
        "candidate_rule_changed_after_outcomes": False, "orders": 0, "services_changed": 0})
    print([(g["market"], g["campaign_gate"], g["paired_improvement_cases"]) for g in groups])

if __name__ == "__main__":
    main()
