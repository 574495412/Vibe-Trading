from write_plan import write,row
write('review_plan_16_23.json',[
 row(16,'On May 1, 2024, MetLife, Inc. announced','to repurchase its common stock.',change='new',note='New3bexplicit;announcementMay1notboardapprovalday.'),
 row(17,'On May 3, 2024, the Audit Committee of EA, upon delegation','at any time.',change='replacement',date='2024-05-03',date_text='May 3, 2024',effective='2024-05-09',effective_text='May 9, 2024',note='AuditCommitteeauthorizedonfullBoarddelegationMay3;new5breplacesoldexpiringMay8;startMay9separate. DonotstatefullBoarddirectlyvotedthatday.'),
 row(18,'On May 3, 2024, the Company’s board','to acquire any of its common stock.',date='2024-05-03',date_text='May 3, 2024',note='1.2bcommon;expiryMay2027notexactstart;noexplicitpriorcomparison.'),
 row(19,'On May 29, 2024, the Company issued','2023 stock repurchase program is depleted .',note='2024program2bstartsAugust1OR2023depletiondate;noexactunconditionalstartcanbeencoded. Preservealternativeconditionverbatim,approvaldayunknown;do notpickearlier/laterlogicnotstated.'),
 row(20,'On May 23, 2024, the Board authorized','without notice at any time.',change='additional',date='2024-05-23',date_text='May 23, 2024',note='Additional1b;0.5bpriorremainingnotincrement. May23approvaldistinctMay30filing.'),
 row(21,'6. Authorization of the Board to repurchase','228,192,911 864,051 83,312 —',scope='ordinary_equity',state='unresolved',note='Annualshareholdermandatetoboard,notconfirmednewboardprogram/cap;match2022/2023NXPIunknownpolicy.'),
 row(22,'On June 19, 2024, AutoZone','its ongoing share repurchase program.',change='additional',note='June19pressreleasevsJune20filing;neitherexplicitboardapprovalday;additional1.5bnotexecutedquantity.'),
 row(23,'The Company continues to be authorized','prevailing market conditions.',change='not_current',state='historical_authorization_execution',note='ReaffirmsJanuary2023/April2024programs;notnewJuneapproval.SCBOct1effectivenessunrelatedtobuyback.')])
