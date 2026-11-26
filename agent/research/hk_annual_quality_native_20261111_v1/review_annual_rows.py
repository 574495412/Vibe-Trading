"""Build source-bound extraction drafts for explicit review, never a return screen."""
import argparse
import re
import sys

from common import HERE, ROOT, read, save, sha

CKH = {
    2020: (35, '1,210,976', '1,232,244'),
    2021: (37, '1,254,596', '1,210,976'),
    2022: (36, '1,213,526', '1,254,596'),
    2023: (36, '1,148,437', '1,213,526'),
    2024: (36, '1,158,903', '1,148,437'),
    2025: (35, '1,112,542', '1,158,903'),
    2026: (50, '1,155,673', '1,112,542'),
}
ADMIN = {'10178331', '11586064', '12077639'}
CURRENCIES = {'0001.HK':'HKD', '0005.HK':'USD', '0388.HK':'HKD', '1299.HK':'USD'}


def compact(text):
    return ' '.join(text.split())


def find_evidence(pages, currency, preferred):
    aliases = {'HKD': r'HK\$|Hong Kong Dollar', 'USD': r'US\$|US dollars', 'CNY': r'RMB|Renminbi'}
    order = list(dict.fromkeys([preferred, *sorted(pages)]))
    # Exact glossary definitions take priority over incidental cash amounts.
    if currency=='HKD':
        for page in order:
            for line in pages[page].splitlines():
                if re.search(r'\$m\s+Hong Kong dollar in million',line,re.I):
                    return dict(page=page,quote=line,role='unit_header')
    for page in order:
        lines = pages[page].splitlines()
        for i,line in enumerate(lines):
            if not re.search(aliases[currency],line,re.I):
                continue
            quote = '\n'.join(lines[max(0,i-3):i+7])
            if re.search(r'million|\$m',quote,re.I):
                return dict(page=page, quote=quote, role='unit_header')
    raise ValueError(('No original currency/scale text',currency,preferred))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    out.mkdir(parents=True,exist_ok=False)
    metadata={r['news_id']:r for r in read(HERE/'protocol.json')['source_documents']}
    documents={r['news_id']:r for r in read(HERE/'capture_sources_v1.json')['documents']}
    index=read(HERE/'runtime/candidate_index_v1/index.json')
    records=[];review=[]
    sys.path.insert(0,str(ROOT/'agent'))
    from src.tools.doc_reader_tool import DocReaderTool
    for item in index:
        news=item['news_id'];meta=metadata[news];document=documents[news]
        pages={p['page']:p['text'] for p in read(document['text_path'])}
        year=meta['collection_year']-1;currency=CURRENCIES.get(item['symbol'],'CNY')
        record=dict(symbol=item['symbol'],news_id=news,source_sha256=document['sha256'],
                    document_url=meta['document_url'],release_utc=meta['release_utc'],
                    period_start=f'{year}-01-01',period_end=f'{year}-12-31',
                    classification='annual_financial',source_review_status='unreviewed',fields={})
        if news in ADMIN:
            record['classification']='nonfinancial'
            record.update(period_start=None,period_end=None)
            selected=set(pages)
        else:
            candidates=item['candidates']['profit']
            if item['symbol']=='3988.HK':candidates=[c for c in candidates if c['page']>100]
            profit=candidates[0]
            profit_text=re.split(r'profit for the year|profit after tax|net profit',profit['row'],flags=re.I)[1]
            number=re.findall(r'\(?-?\d[\d,]*(?:\.\d+)?\)?',profit_text)[0]
            if item['symbol']=='0001.HK':
                asset_page,assets,previous=CKH[meta['collection_year']]
            elif item['symbol']=='3988.HK':
                matches=[n for n,tx in pages.items() if re.search(r'^CONSOLIDATED STATEMENT OF FINANCIAL POSITION\s*$',tx,re.M) and re.search(r'^Total assets\s+[\d(]',tx,re.M)]
                asset_page=min(matches)
                line=next(l for l in pages[asset_page].splitlines() if re.match(r'^Total assets\s+[\d(]',l))
                assets,previous=re.findall(r'\d[\d,]*',line)[:2]
            else:
                options=[a for a in item['candidates']['assets'] if profit['page']<=a['page']<=profit['page']+5]
                if not options:raise ValueError(('No source face assets table nearby',news,profit['page']))
                choice=options[0];asset_page=choice['page'];numbers=re.findall(r'\d[\d,]*',choice['row'])
                if item['symbol']=='0388.HK':assets,previous=numbers[2],numbers[5]
                else:assets,previous=numbers[:2]
            selected={profit['page'],asset_page}
            for name,display,page in [('consolidated_profit_after_tax',number,profit['page']),('total_assets',assets,asset_page),('previous_total_assets',previous,asset_page)]:
                lines=pages[page].splitlines()
                line=next(l for l in lines if display in l and (name!='consolidated_profit_after_tax' or 'profit' in l.lower()))
                # A whole source header preserves discontiguous year labels,
                # multiple-currency columns and the exact total column layout.
                header='\n'.join(lines[:20])
                additional_headers=[]
                if str(year-1 if name=='previous_total_assets' else year) not in header:
                    year_line=next(l for l in lines if str(year-1 if name=='previous_total_assets' else year) in l)
                    additional_headers=[dict(page=page,role='column_header',quote=year_line)]
                scope_page=profit['page']
                scope_line=next(l for l in pages[scope_page].splitlines() if 'consolidated' in l.lower())
                unit=find_evidence(pages,currency,page)
                field=dict(display_value=display,scope='consolidated',currency=currency,scale=1000000,
                           start=f'{year}-01-01' if name=='consolidated_profit_after_tax' else None,
                           end=f'{year-1 if name=="previous_total_assets" else year}-12-31',
                           evidence=[dict(page=page,role='row',quote=line),
                                     dict(page=page,role='column_header',quote=header),
                                     unit,dict(page=scope_page,role='scope_header',quote=scope_line),*additional_headers])
                record['fields'][name]=field
                selected.add(unit['page'])
            review.append(dict(symbol=item['symbol'],news_id=news,year=year,currency=currency,
                               profit=number,assets=assets,previous=previous,
                               profit_page=profit['page'],assets_page=asset_page,
                               profit_headers=profit['headers'],assets_header=pages[asset_page].splitlines()[:20],
                               document=meta['document_url'],review_status='unreviewed'))
        receipts=[]
        for page in sorted(selected):
            result=__import__('json').loads(DocReaderTool().execute(file_path=document['path'],pages=str(page)))
            assert result['status']=='ok' and not result['truncated'],(news,page)
            target=out/f'{news}_p{page}.json';save(target,result)
            receipts.append(dict(page=page,path=str(target),sha256=sha(target)))
        record['native_page_receipts']=receipts
        records.append(record)
        save(out/'draft_statements.json',records);save(out/'review_sheet.json',review)
        print(item['symbol'],year,news,record['classification'],{k:v['display_value'] for k,v in record['fields'].items()},flush=True)
    save(HERE/('draft_review_'+args.batch+'.json'),dict(statements=len(records),financial_statements=len(review),
                                              native_admitted=False,review_status='unreviewed',
                                              draft_path=str(out/'draft_statements.json'),draft_sha256=sha(out/'draft_statements.json')))


if __name__=='__main__':main()
