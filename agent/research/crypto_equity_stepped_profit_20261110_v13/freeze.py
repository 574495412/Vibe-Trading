"""Freeze one source-fixed profit milestone rule before account outcomes."""

from datetime import datetime, timezone
from pathlib import Path
import os
import yaml

from common import HERE, ROOT, read, save, sha

v8=HERE.parent/"crypto_equity_entry_quality_20261110_v8"
old=read(v8/"protocol_v3.json")
assert not (HERE/"protocol.json").exists()
for name in [v8.name,"crypto_equity_liquidity_20261110_v9","crypto_equity_native_replay_20261110_v10",
        "crypto_equity_feasibility_20261110_v11","crypto_equity_direction_20261110_v12"]:
    for f,d in read(HERE.parent/name/"completion.json")["evidence_hashes"].items():
        assert sha(f)==d,f
prior=read(HERE/"prior_source_receipt.json")
assert sha(prior["snapshot"])==prior["sha256"]
rows=read(v8/"results.json")["accounts"]
parents=[r for r in rows if (r["market"]=="US" and r["policy"]=="on") or (r["market"]=="HK" and r["policy"]=="off")]
assert len(parents)==16
inputs=HERE/"runtime/inputs_v1"
inputs.mkdir(parents=True,exist_ok=False)
paths={}
for row in parents:
    for s in yaml.safe_load((Path(row["run_dir"])/"data_bridge.yaml").read_text())["sources"]:
        if s["path"] not in paths:
            target=inputs/(sha(s["path"])+"_"+Path(s["path"]).name)
            if target.exists():
                assert sha(target)==sha(s["path"])
            else:
                os.link(s["path"],target)
            paths[s["path"]]=str(target)
save(inputs/"prepared.json",{"path_map":paths,"input_hashes":{f:sha(f) for f in paths.values()},
    "original_input_bytes_unchanged":True,"new_features_or_factor_values":False})
save(HERE/"preparation.json",{"prepared_sha256":sha(inputs/"prepared.json")})
p={k:old[k] for k in ["windows","costs","claim_cases","campaign_gate","monthly_gate","metric_preference","protected_hashes"]}
known=old["known_candidates"]+rows
for name in ["crypto_equity_feasibility_20261110_v11","crypto_equity_direction_20261110_v12"]:
    known+=read(HERE.parent/name/"results.json")["accounts"]
p.update(schema="crypto-equity-stepped-profit.v13",frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    methods=["off","on"],expected_accounts=32,parents=parents,known_candidates=known,
    financial_parity_files=old["financial_parity_files"]+["campaigns.json"],
    owner={"version":"0.1.18","native":"hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench;GlobalEquityEngine cash execution",
        "local":"additional stepped20_25_40 mode in existing EquityProfitGuardMixin;no new factor or replacement execution engine"},
    rules="StrongestUSparentADX25on/monthlyactualhelddrop1/10slots100%;HKparentADXoff/monthlyactualhelddrop1/3slots80%. Same nativefees,lots,volumefraction.001,actions,T1/T2,TTL5. Off exactparent. On: cumulative native campaign net liquidation trading PnL/firstopeningnotional strictly>20/25/40% ratchets locked net dollars to7/15/25%ofthat initialnotional. Includesrealizedpartialexits/remainingentryfee/hypotheticalclosefeeandslippage;excludescashdividends. No addedstopbefore20%;originalmonthly/forcedexitsremain. Dailyclose-observed netPnL<=lockedPnL latchesexit,nextnativeopen priced/funded/capacityconstrained sale;not fillatfloor. Ownsymbolpendingbuyscancel;same-dayreentryblocked;laterscheduledselectionallowed. Nondividendcorpactionsprocessedfirstandcancelpreactionintent. No sourcecallbackintrabarhigh/low replication. Existinghalf_arm_gain remainsdefaultunchanged.",
    profit_tiers=[[.20,.07],[.25,.15],[.40,.25]],strict_thresholds=True,
    source_audit_sha256=sha(HERE/"source_audit.json"),parent_completion_sha256=sha(v8/"completion.json"),
    limitations=old["limitations"]+["OfficialFreqtrade stepped-stoploss documentation is an example,not a validated profitable strategy",
        "Sourceprofit/entryprice/riskstopsemantics adaptedtofirstnotional netcampaign dollars;not exactreplication",
        "Dailyclose nextopen timing excludes sourceintrabarstopmatching andcannot guarantee positiveexitprofit acrossgaps",
        "No additionalpre20% hardstop;baselineexitsremain;no newalpha orfactorvalidity claim",
        "MostrecentHKfeasibility/direction return frontier retained;windows/history alreadyobserved andoverlap"],
    new_account_outcomes_seen=0,new_factors=0,factor_calls=0)
files=[Path(f) for f in read(HERE.parent/"crypto_equity_feasibility_20261110_v11/protocol.json")["source_hashes"]
    if f.startswith(str(ROOT/"agent/backtest"))]
files += [ROOT/f for f in ["agent/tests/test_stepped_profit_guard.py","agent/tests/test_equity_profit_guard.py",
    "agent/src/tools/backtest_tool.py","agent/src/tools/autopilot_tool.py",
    "agent/src/skills/factor-research/SKILL.md","agent/src/skills/strategy-dev-manager/SKILL.md"]]
files += [HERE/f for f in ["common.py","freeze.py","run_native.py","preflight.py","verify.py","guard_audit.py",
    "target_audit.py","decide.py","source_audit.json","prior_source_receipt.json"]]
files += [Path(r["run_dir"])/"code/signal_engine.py" for r in parents]
p["source_hashes"]={str(f):sha(f) for f in files}
p["input_hashes"]=read(inputs/"prepared.json")["input_hashes"]
source=read(HERE/"source_audit.json")["crypto_owner"]["source"]
p["source_learning"]={source:sha(source)}
for f,d in {**p["source_hashes"],**p["source_learning"],**p["protected_hashes"]}.items():
    assert sha(f)==d,f
    target=HERE/"runtime/frozen_sources"/(d+"_"+Path(f).name)
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
save(HERE/"protocol.json",p)
save(HERE/"freeze_receipt.json",{"protocol_sha256":sha(HERE/"protocol.json"),"new_account_outcomes_seen":0,
    "source_fixed_tiers":True,"fresh_native_accounts":32,"fresh_off_controls":16,
    "new_factors":0,"factor_calls":0,"parameters_optimized":False,"independent_oos":False})
print("FROZEN32native accounts;16strong-parent controls;0newfinancialoutcomes")
