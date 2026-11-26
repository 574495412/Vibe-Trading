from write_plan import write,row
write('review_plan_48_56.json',[
 row(48,'On November 9, 2023 , Assurant','exclusive of commissions.',note='600mcommonauthorization;announcementnotexplicitapprovalday;priorcomparisonunstated.'),
 row(49,'On November 16, 2023, Motorola','with no expiration date for the program.',change='increase',note='2badditionalincreasebringingprogramto18b;not18bnewcap. Source laterodd15.4billionsharesunitnotparsedorcorrrected;dividendexcluded;approvaldayunknown.'),
 row(50,'On November 27, 2023, The Kraft','to offset the dilutive effect of equity-based compensation.',note='3bprogram plusongoingcompensationoffsetrepurchases;notproof3baddedtoanexistingboardauthorization. Announcementnotapprovalday;expiryDecember2026notstart.'),
 row(51,'Under the ASR Agreements, the Company will repurchase','on November 27, 2023.',date='2023-11-27',date_text='November 27, 2023',note='CurrentNov27boardapprovedprogramdisclosedviaNov29ASR;Dec1future10badvanceand6.8binitialdelivery notcompletedexecution. Priorprogramrelationunstated;readadditionalfullItem1agreementcontextseparately.'),
 row(52,'The Press Release also announced','applicable rules of the Exchange Act.',change='replacement',note='1.5breplacespriorauthorizationwith700mremaining;do notaddpriorcap. November30pressreleasedateisnotexactboardapprovalday.'),
 row(53,'Today, Prudential Financial','as amended.',effective='2024-01-01',effective_text='January 1, 2024',note='1bforfuturecalendar2024;Jan1startnotboardapprovalday. Todayannouncementdoesnotcertifyapprovaldate;priorcomparisonunstated.'),
 row(54,'On December 12, 2023, the Board','attached as Exhibit 99.1.',change='additional',date='2023-12-12',date_text='December 12, 2023',note='27.2madditionalshares,12.8mremaining,40mtotalavailability distinct. Sharesretiredunderprogram generalstatementnotcertifiedexecutedshares.'),
 row(55,'On December 12, 2023, the Board','without prior notice.',change='increase',date='2023-12-12',date_text='December 12, 2023',note='Approvedincreaseofexisting1bbyadditional1b;keepnativeincreasevsnewstandaloneprogramdistinction. Sourcewordduplicationmaybemaybeunchanged.'),
 row(56,'On December 20, 2023, AutoZone','its ongoing share repurchase program.',change='additional',note='Decemberadditional2bseparatefromJuneannouncement;matchingcapnotautomaticduplicatenews. Pressdate notapprovalday.')])
write('qualification_plan.json',[
 dict(i=0,status='deferred_or_contingent',start='The 2023 Stock Repurchase Program will commence',end='on March 1, 2023.'),
 dict(i=2,status='deferred_or_contingent',start='The $ 75 billion authorization takes effect',end='does not have a fixed expiration date.'),
 dict(i=20,status='disclosed_immediate',start='The 2023 Share Repurchase Program is effective immediately.',end='The 2023 Share Repurchase Program is effective immediately.'),
 dict(i=24,status='deferred_or_contingent',start='The new repurchase program, which will become effective',end='of its outstanding common stock.'),
 dict(i=32,status='not_classified',start=None,end=None),
 dict(i=38,status='disclosed_immediate',start='commencing on October 2, 2023,',end='subject to market and other conditions.'),
 dict(i=39,status='disclosed_immediate',start='a new program authorizing the repurchase, effective immediately,',end='with an expected program term of five years.'),
 dict(i=53,status='deferred_or_contingent',start='during the period from January 1, 2024',end='through December 31, 2024.')])
