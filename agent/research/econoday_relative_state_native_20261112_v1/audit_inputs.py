"""Source-readiness diagnostics; never computes factor scores or account NAV.

The frozen support gate can fail on an upper bound before admitting individual
US values. This avoids implementing a trading signal from an incomplete feed.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = read(protocol["parent_prepared"])
    item = parent["markets"]["US"]
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    assert sha(item["bridge"]) == item["bridge_sha256"]
    assert sha(item["base_config"]) == item["base_config_sha256"]
    clocks = read(protocol["decision_clocks"])
    catalog = read(HERE / "catalog.json")
    selections = read(HERE / "selections.json")
    receipts = read(HERE / "article_receipts.json")
    assert read(HERE / "capture_terminal.json")["status"] == "complete"
    assert len(selections) == len(receipts) == 42
    assert [r["decision"] for r in selections] == item["calendars"]["monthly"]["decisions"]
    by_fid = {r["fid"]: r for r in receipts}
    assert len(by_fid) == 42
    metric = re.compile(r"\b(?:ECDI|RPI)(?:-P)?\b|Consensus\s+Divergence\s+Index|Relative\s+(?:Economic\s+)?Performance\s+Index", re.I)
    body_date_pattern = r"Global\s+Economics\s*[-–]\s*([A-Z][a-z]+\s+\d{1,2},\s+\d{4})"
    checks = []
    for selection in selections:
        day = selection["decision"]
        cutoff = datetime.fromisoformat(clocks[day]["asof"])
        assert datetime.fromisoformat(selection["decision_at"]) == cutoff
        # Independent scalar selection against the entire captured catalog.
        eligible = [r for r in catalog if datetime.fromisoformat(r["available_at"]) <= cutoff]
        latest_time = max(datetime.fromisoformat(r["available_at"]) for r in eligible)
        latest = [r for r in eligible if datetime.fromisoformat(r["available_at"]) == latest_time]
        assert len(latest) == 1 and latest[0] == selection["article"]
        # Future deletion leaves this selection exact; no latest-invalid fallback.
        past = [r for r in catalog if datetime.fromisoformat(r["available_at"]) <= cutoff]
        assert max(past, key=lambda r: r["available_at"]) == selection["article"]
        receipt = by_fid[selection["article"]["fid"]]
        assert receipt["status_code"] == 200 and receipt["complete"]
        assert receipt["source_url"] == receipt["returned_url"]
        assert sha(receipt["path"]) == receipt["captured_bytes_sha256"]
        raw = Path(receipt["path"]).read_bytes().decode("utf-8")
        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        text = " ".join(soup.get_text(" ", strip=True).split())
        body_dates = re.findall(body_date_pattern, text)
        assert len(body_dates) == 1, (day, body_dates)
        body_day = datetime.strptime(body_dates[0], "%B %d, %Y").date()
        assert str(body_day) == receipt["printed_date"]
        available = datetime.combine(body_day + timedelta(days=1), datetime.min.time(), ZoneInfo("America/New_York")) + timedelta(hours=1)
        assert available.astimezone(timezone.utc) == datetime.fromisoformat(receipt["available_at"])
        assert available <= cutoff
        age = (cutoff.astimezone(ZoneInfo("America/New_York")).date() - body_day).days
        in_age = 0 <= age <= protocol["maximum_age_calendar_days"]
        names = sorted(set(m.group() for m in metric.finditer(text)))
        # This is deliberately an UPPER BOUND, not qualified US state admission.
        # An article with any family name could still lack a valid US headline
        # point, provider interpretation or original-vintage certification.
        possible = bool(names) and in_age
        checks.append(dict(decision=day, decision_at=cutoff.isoformat(), fid=receipt["fid"],
                           printed_date=str(body_day), available_at=receipt["available_at"],
                           source_url=receipt["source_url"], body_date_matches_catalog=True,
                           source_sha256=receipt["captured_bytes_sha256"], age_calendar_days=age,
                           metric_names_present=names, potential_text_state_support=possible,
                           state_admitted=False, state_value=None,
                           reason="unadmitted_index_article" if possible else "no_supported_index_text_or_stale"))
    maximum = sum(c["potential_text_state_support"] for c in checks)
    minimum = protocol["minimum_input_support"]["known_decisions_gte"]
    assert maximum < minimum, "Upper bound passes: perform full native admission before financial work"
    save(HERE / "input_checks.json", checks)
    save(HERE / "results.json", dict(
        status="input_support_rejected_before_native_financial_run",
        actual_source_articles_captured=len(receipts), all_http200_complete_no_redirect=True,
        source_body_and_catalog_dates_matched=len(checks),
        original_decision_and_latest_source_checks=len(checks),
        maximum_possible_supported_text_states=maximum, required_known_states=minimum,
        missing_index_text_or_stale=len(checks)-maximum,
        potential_support_by_year=dict(Counter(c["decision"][:4] for c in checks if c["potential_text_state_support"])),
        admitted_states=0, index_points_extracted=0,
        positive_and_negative_support_not_yet_qualified=True,
        native_attempts=0, native_factor_analysis_calls=0, new_registry_definitions=0,
        actual_successful_native_accounts=0, actual_initial_bench_rows=0,
        return_metrics=None, old_quote_inputs_hash_checked=len(item["input_hashes"]),
        financial_rules_not_retuned=True, truncated_window_not_substituted=True,
        no_older_source_substitution=True, no_ecdi_rpi_numerical_equivalence_assumed=True,
        historical_first_seen_certified=False, independent_oos=False,
        selected_new_candidate=None, research_promotion=False, goal_complete=False,
        orders_submitted=0, services_changed=0, production_eligible=False,
        repository_head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        completed_at=datetime.now(timezone.utc).isoformat()))
    print("INPUT_SUPPORT_REJECTED", maximum, "maximum /", minimum, "required; 0 native accounts")


if __name__ == "__main__":
    main()
