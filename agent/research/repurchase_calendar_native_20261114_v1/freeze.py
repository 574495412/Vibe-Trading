from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 assert not (HERE/'protocol.json').exists()
 paths={'ledger':'agent/research/repurchase_news_2026_native_20261114_v1','rules':'agent/research/repurchase_rules_source_20261114_v1','corpus':'agent/research/policy_full_corpus_native_20261113_v1','baseline_accounts':'agent/research/us_momrev_bridge_native_20261113_v2/runtime/accounts_v1/accounts.json','universe_panel':'agent/research/us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv'}
 pins={k:dict(path=str(ROOT/p),sha256=sha(ROOT/p/Path('evidence_manifest.json'))if k in ['ledger','rules']else sha(ROOT/p/Path('terminal_evidence_manifest.json'))if k=='corpus'else sha(ROOT/p))for k,p in paths.items()}
 protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before new notification projections,matching prices,policy tests or account economics',study_type='strategy,notcrosssectionalfactor;do not inventICforconstantpositiveeventflags',source='QuantConnectDocumentation22c9609c95843e716471c5bd5c129c69a483e281 classic3calendar-daynotification;explicitSECintentions-onlymulti-issueradaptation,notAAPL/vendor/Leanreplication',
  notification='Native exact reviewed currentauthorizationdisclosure excluding pureextension;allnew/increase/additional/replacement/combined/carryover/unspecified intentionalcapacity;historicalASRnotcertifiedtransactions,unresolvedneverpositive',
  identity='Oneoriginalversionperevent;dedupidenticalsourcesha+symbol;notificationidimmutablelink. Source-disclosureidentityisnotcertifiedeconomicprogramdedup;allpositiveupdatesrefreshclockbeforedeadlinecheck.',
  clocks='Actual2026reviewskeptunchanged;explicitcounterfactualcopiesrelation+termsclocktosourceacceptance+1h;firstvisibleXNYScompletedclose;noearlierdatebackfill. Deadline=observedclosetime+3NewYorklocalcalendardays,not3sessionsor72UTChoursthroughDST.',
  execution='Nativecashdayorders;next-sessionbuy_open/sell_openaftercompletedclose;newnoticewhileheldrefreshesclockwithoutscaling;sourceintradayfillnotreplicated;noexpiredentryretry',
  sizing='Fixed2022US495originalids,positiveclose>=5andpositiveobservedvolume;splitnativeavailablecash equally among fresh eligible notifications,quantityfloor(budget/knownclose),nativecash_budgetandfeesfittingcanonlyreduce;existingpositionsnotrebalanced;sourcepriority(sourceavailable,symbol,link)',
  missing='No-zero-fillnewsvalues. Allunreviewedready/nonhit,unknowncaptures,andunresolvedreviewareuncertainsourceupdates. Freshentryblockedwhenissueruncertaintyobservedsamedecision;anysuchsourceupdatewhileheldraisesUNKNOWNbeforeexit/refresh. No unobservednewsabsencecertification.',
  cases=['baseline_standard','baseline_stress','source_standard','source_stress'],
  account='2023Apr3-2026Sep30/USD10000/fixed2022US495+8execution-successorquotes/wholeunleveredcash/nativecashsettlement/noallcashdividends;commission.003min1slippage.001,stressall2x. BaselineoriginalmonthlyTop10drop1adaptivebudgetunchanged;newstrategyexplicitdaily3calendarclock.',
  target=dict(calendar_net_CAGR_min=.5,max_drawdown_max=.25),promotion='Sourcecoverage/modernretrospectivereviewandepisodeidentityuncertified;evencompletedconditionalaccountnotvendorreplication,independentOOS,paperorliveapproval. No goalcompletionwhileevidencegapsremain.',
  no_rescue='Freezepositivefilter,3calendarclock,allocation,entryfilter,unknownstop,pool,costs,window;preserveUNKNOWNwithoutdroppingfilingsorshorteningaccount',
  inputs=pins,new_Registry_definitions=0,new_factor_analysis_calls=0,new_market_requests=0,new_dividend_requests=0,new_corporate_action_requests=0,orders=0,services_changed=False,goal_complete=False)
 (HERE/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2)+'\n');print('FROZEN_SOURCE3CALENDAR_STRATEGY',sha(HERE/'protocol.json'))
if __name__=='__main__':main()
