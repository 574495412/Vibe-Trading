from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def write(name,rows):
 p=HERE/name;assert not p.exists();p.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
def row(i,start,end,change='unspecified',scope='common_equity',date=None,date_text=None,state='current_authorization_disclosure',note='',**kw):
 return dict(i=i,start=start,end=end,change=change,scope=scope,date=date,date_text=date_text,state=state,note=note,**kw)
if __name__=='__main__':
 write('review_plan_00_07.json',[
 row(0,'On January 9, 2023, Agilent','will commence on March 1, 2023.',effective='2023-03-01',effective_text='March 1, 2023',note='Announcement day is not explicit board approval day;future start March1. New program disclosed but prior-program comparison unspecified.'),
 row(1,'On January 25, 2023, the Board authorized','The program may be suspended or discontinued at any time.',change='replacement',scope='issuer_share_program_unspecified',date='2023-01-25',date_text='January 25, 2023',note='Incremental1b described but explicitly replaces prior program;do not sum caps. Common stock appears in price/discretion and dividend language,not in authorized purchase class.'),
 row(2,'On January 25, 2023, the Board of Directors authorized','and it may be suspended or discontinued at any time.',change='replacement',date='2023-01-25',date_text='January 25, 2023',effective='2023-04-01',effective_text='April 1, 2023',note='75b replaces25b authorization;April1start separate fromJanuary25boardapproval. No executed purchases inferred.'),
 row(3,'On January 27, 2023, the Company announced that its Board','through privately negotiated transactions, or otherwise.',change='additional',note='Additionalcommonstockprogram;announcement date not explicit approval date. Dividend excluded.'),
 row(4,"Align's Board of Directors has approved",'is attached hereto as Exhibit 99.1.',note='Common authorization disclosed;three-year intent not executedvolume;no exact approval day orprior comparison.'),
 row(5,"Meta's board of directors has authorized",'under the Exchange Act.',change='increase',note='2017program plus40b increase announcedFebruary1.10.87b remaining is prior balance,not increment or newceiling. No explicit board approvalday.'),
 row(6,'On February 2, 2023, the Company issued a press release announcing that','is incorporated herein by reference.',change='additional',note='1b additional commonstock;Feb2 announcement is not boardapprovalday;dividend dates not buybackeffective dates.'),
 row(7,'On January 31, 2023, the board of directors','using the Company’s working capital.',change='replacement',date='2023-01-31',date_text='January 31, 2023',note='New2b succeeds entire prior2b plan;Feb2025expiration is not start;no executedamount.')])
