"""Auxiliary source diagnostic, fixed GKG2.1 codebook fields; no issuer admission."""
import csv,io,math
FIELDS=['record_id','date','source_collection','source_common_name','document_url','counts','enhanced_counts','themes','enhanced_themes','locations','enhanced_locations','persons','enhanced_persons','organizations','enhanced_organizations','tone','enhanced_dates','gcam','sharing_image','related_images','social_image_embeds','social_video_embeds','quotations','all_names','amounts','translation_info','extras']
def parse(text,stamp):
    rows=list(csv.reader(io.StringIO(text),delimiter='\t',quoting=csv.QUOTE_NONE));records=[];seen=set()
    if not rows:raise ValueError('Empty batch is not measured zero news')
    for row in rows:
        if len(row)!=len(FIELDS):raise ValueError('GKG2.1 requires27 fields')
        values=dict(zip(FIELDS,row,strict=True));identifier=values['record_id']
        if values['date']!=stamp or not identifier.startswith(stamp+'-') or identifier in seen:raise ValueError('Duplicate or cross-batch identity')
        seen.add(identifier)
        if values['source_collection']!='1' or not values['document_url'].startswith(('http://','https://')):raise ValueError('Not a web article')
        tone=float(values['tone'].split(',')[0])
        if not math.isfinite(tone) or not -100<=tone<=100:raise ValueError('Invalid source tone')
        records.append(dict(gkg_record_id=identifier,gkg_date=values['date'],source=values['source_common_name'],document_url=values['document_url'],organizations=values['organizations'],enhanced_organizations=values['enhanced_organizations'],document_tone=tone))
    return records
