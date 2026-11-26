"""Record the ten full-primary manual reviews; do not infer exhibit content."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n')


def main():
    assert not (HERE / 'reviews.json').exists()
    cases = read(HERE / 'protocol.json')['cases']
    texts = {r['source_id']: r for r in read(HERE / 'source_texts.json')}
    selections = {
        '0001336920__0001336920-22-000013': ('LEIDOS HOLDINGS, INC.', 'existing_program_execution_arrangement',
            'These repurchases will be conducted under the Company’s ongoing share repurchase authorization.',
            'ASR arrangement explicitly under ongoing authority;not a new authority notice or certified executed purchase.'),
        '0000746515__0001564590-22-017444': ('EXPEDITORS INTERNATIONAL OF WASHINGTON, INC.', 'distribution_disclosure',
            'issued a press release announcing a semi-annual cash dividend.',
            'Primary describes a distribution announcement;no new authorization notice in these bytes. No dividend accounting added.'),
        '0000891103__0000950103-22-007849': ('MATCH GROUP, INC.', 'business_personnel_update',
            'A copy of Match Group’s press release announcing the executive leadership changes discussed above is filed as Exhibit 99.1 to this Current Report on Form 8-K and is incorporated herein by reference.',
            'Leadership and compensation disclosure;equity awards are not issuer repurchase authorization.'),
        '0001116132__0001140361-22-018834': ('Tapestry, Inc.', 'financing_or_security_terms',
            'The New Revolving Credit Facility may be used to finance the working capital needs, capital expenditures, permitted investments, share purchases, dividends and other general corporate purposes of the Company and its subsidiaries (which may include commercial paper back-up).',
            'Potential permitted financing uses and conditional senior-note redemption are not a new issuer-equity repurchase authority.'),
        '0000866787__0001171843-22-006485': ('AUTOZONE, INC.', 'business_personnel_update',
            "On October 6, 2022, AutoZone, Inc. announced that Bill Hackney will return to AutoZone as Senior Vice President, Merchandising, Customer Satisfaction.",
            'Personnel appointment,not a new issuer-equity repurchase authority.'),
        '0000004127__0000004127-23-000008': ('Skyworks Solutions, Inc.', 'distribution_disclosure',
            'On February 6, 2023, the Registrant announced that its board of directors had declared a cash dividend on the Registrant’s common stock of $0.62 per share, payable on March 21, 2023, to its stockholders of record as of the close of business on February 28, 2023.',
            'Primary Item8.01 distribution disclosure;earnings release linked but not read. Legacy internal heading whitespace failure retained.'),
        '0001590895__0001193125-24-231231': ('CAESARS ENTERTAINMENT, INC.', 'financing_or_security_terms',
            'announced the pricing of $1.10 billion aggregate principal amount of 6.000% Senior Notes due 2032 (the “Notes”).',
            'Senior-note pricing,not a new issuer-equity repurchase authority;linked press release not read.'),
        '0001590895__0001193125-24-232239': ('CAESARS ENTERTAINMENT, INC.', 'financing_or_security_terms',
            'delivered a notice of conditional partial redemption (the “Redemption”) for $1.065 billion of the Company’s outstanding 8.125% Senior Notes due 2027 (the “Notes”)',
            'Conditional debt redemption;receipt of new note proceeds is a stated condition,not certified completed redemption or equity repurchase.'),
        '0000070858__0001193125-25-164439': ('BANK OF AMERICA CORPORATION', 'financing_or_security_terms',
            'On July 24, 2025, the Corporation sold 2,500,000 Depositary Shares (the “Depositary Shares”), each representing a 1/25 th interest in a share of the Series UU Preferred Stock.',
            'Preferred issuance and related restrictions,including conditional common-equity repurchase restrictions if preferred distributions are unpaid. Not a new common-equity authorization or proof that existing repurchases are unaffected.'),
        '0000883241__0001193125-26-084396': ('SYNOPSYS, INC.', 'execution_arrangement_without_new_authorization_in_primary',
            'issued a press release announcing its entry into an accelerated share repurchase agreement with The Bank of Nova Scotia to repurchase an aggregate of $250 million of shares of Synopsys common stock.',
            'ASR agreement notice without a new approval/authorization notice in the primary. No completed purchase or exhibit-based authority is inferred.'),
    }
    assert set(selections) == {r['source_id'] for r in cases}
    known = datetime.now(timezone.utc).isoformat()
    documents = []; relations = []; reviews = []; notes = []
    for case in cases:
        sid = case['source_id']; original = case['event']; item = texts[sid]
        identity, topic, evidence, note = selections[sid]
        text = item['visible_text']
        assert identity in text and evidence in text
        eid = sid+'__'+case['symbol']; version = item['content_sha256'][:16]
        link = eid+':full-primary-review-v1'
        documents.append(dict(event_id=eid, version_id=version, symbol=case['symbol'],
            issuer_id='cik:'+original['cik'], published_at=original['published_at'],
            available_at=original['modeled_available_at'], source_url=original['source_url'],
            content_sha256=item['content_sha256']))
        relations.append(dict(link_id=link, event_id=eid, version_id=version,
            symbol=case['symbol'], issuer_id='cik:'+original['cik'], known_at=known,
            relation='direct_business_subject', identity_evidence=identity,
            relation_evidence=text, review_method='manual_full_primary_review'))
        reviews.append(dict(link_id=link, review_known_at=known,
            classification='no_current_authorization_notice_in_primary', review_topic=topic,
            scope='full_visible_primary_only', visible_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
            scope_start=0, scope_end=len(text), review_evidence=evidence,
            review_method='manual_full_primary_review'))
        notes.append(dict(source_id=sid, reviewed_at=known, full_visible_characters_read=len(text),
            review_note=note, external_exhibits_read=False, independent_second_reviewer=False,
            source_statement_of_new_authority=False, no_other_company_news_certified=False))
    save('documents.json', documents); save('relations.json', relations)
    save('reviews.json', reviews); save('manual_review_notes.json', notes)
    print('RECORDED10 actual-clock manual primary reviews;no executed amounts or new authorizations')


if __name__ == '__main__':
    main()
