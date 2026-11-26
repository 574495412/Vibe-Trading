"""Independent scalar scoring/token coverage and separately reloaded model."""
from decimal import Decimal,localcontext
import hashlib,json,math
import sentencepiece as sp
from common import HERE,read,save,sha
from src.quantlib.frozen_nli import FrozenPolicyNLI


def main():
    plan=read(HERE/'verification_plan.json')
    docs=read(HERE/'runtime/documents.json');results=read(HERE/'runtime/classifications.json')
    tokenizer=sp.SentencePieceProcessor(model_file=str(HERE/'runtime/model/spm.model'))
    blocks=0;max_error=0.;token_count=0
    for row in docs:
        ids=[tokenizer.piece_to_id(x)for x in tokenizer.encode(row['text'],out_type=str)]
        result=results[row['event_id']]
        assert result['tokens']==len(ids)
        assert result['tokens_sha256']==hashlib.sha256(json.dumps(ids,separators=(',',':')).encode()).hexdigest()
        assert result['text_sha256']==hashlib.sha256(row['text'].encode()).hexdigest()
        end=0;weighted=[Decimal(0)]*3
        with localcontext()as context:
            context.prec=48
            for chunk in result['blocks']:
                start,end_expected=end,min(end+192,len(ids))
                assert chunk['start']==start and chunk['end']==end_expected
                subset=ids[start:end_expected]
                assert chunk['tokens_sha256']==hashlib.sha256(json.dumps(subset,separators=(',',':')).encode()).hexdigest()
                values=[Decimal(str(x[0]))for x in chunk['logits']]
                terms=[(x-max(values)).exp()for x in values];denominator=sum(terms)
                scores=[x/denominator for x in terms]
                max_error=max(max_error,*[abs(float(x)-y)for x,y in zip(scores,chunk['scores'])])
                weighted=[x+len(subset)*y for x,y in zip(weighted,scores)]
                end=end_expected;blocks+=1
            assert end==len(ids)
            predicted=[float(x/end)for x in weighted]
        ordered=['hawkish','dovish','neutral']
        max_error=max(max_error,*[abs(x-result['scores'][name])for x,name in zip(predicted,ordered)])
        assert result['stance']==ordered[max(range(3),key=predicted.__getitem__)]
        token_count+=len(ids)
    assert max_error<plan['scalar_absolute_tolerance']
    model=FrozenPolicyNLI(HERE/'runtime/model');probes=[]
    for event_id in plan['reload_events']:
        doc=next(row for row in docs if row['event_id']==event_id)
        actual=model.score(doc['text']);expected=results[event_id]
        assert actual==expected
        # Re-evaluate the first block as independent single-pair forwards. This
        # checks pairing, padding and hypothesis order against persisted logits.
        ids=model.tokenizer.encode(doc['text'])[:192]
        errors=[]
        for j,hypothesis in enumerate(model.hypotheses):
            pair=model.tokenizer.pair(ids,hypothesis)
            with model.torch.inference_mode():
                value=model.model(input_ids=model.torch.tensor([pair]),attention_mask=model.torch.ones((1,len(pair)),dtype=model.torch.int64)).logits[0].tolist()
            errors.extend(abs(a-b)for a,b in zip(value,expected['blocks'][0]['logits'][j]))
        assert max(errors)<plan['single_pair_logit_absolute_tolerance']
        probes.append(dict(event_id=event_id,full_document_exact=True,single_pair_max_logit_error=max(errors)))
    save(HERE/'independent_inference_verification.json',dict(documents=len(docs),tokens=token_count,
        independent_decimal_blocks=blocks,scalar_max_error=max_error,reloaded_documents=probes,
        labels_prompts_chunking_unchanged=True,original_legacy_hardware_equivalence_claimed=False))
    print('VERIFIED_INFERENCE',len(docs),blocks,token_count,max_error,flush=True)


if __name__=='__main__':main()
