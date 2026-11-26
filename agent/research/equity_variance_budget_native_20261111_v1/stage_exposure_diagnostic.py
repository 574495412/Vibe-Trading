"""Stage an attribution-only constant using the evaluation target mean."""
from pathlib import Path
import statistics

import pandas as pd

from common import HERE, read, save, sha


def main():
    for cohort in ('US_early','US_recent','HK'):
        old=HERE/'runtime'/f'inputs_{cohort}'
        out=HERE/'runtime'/f'inputs_matched_{cohort}'
        prep=read(old/'prepared.json')
        assert prep['cohort']==cohort
        (item,)=prep['markets'].values()
        source=Path(item['budget_path'])
        assert sha(source)==item['budget_sha256']
        values=pd.read_csv(source,float_precision='round_trip')
        matched=statistics.mean(values.adaptive.tolist())
        assert .5 <= matched <= 1.
        values['constant']=matched
        out.mkdir()
        path=out/'budget_schedule.csv'
        values.to_csv(path,index=False)
        for name in ('protocol.json','factor_receipts.json'):
            (out/name).hardlink_to(old/name)
        save(out/'scope.json',dict(cohort=cohort,matched_target_mean=matched,
            source_schedule=str(source),source_sha256=sha(source),
            applies_only_to=['constant','standard','zero'],
            future_exposure_schedule_used=True,tradeable_ex_ante=False,
            eligible_for_primary_or_promotion=False))
        item.update(budget_path=str(path),budget_sha256=sha(path))
        prep['source_and_input_hashes'].update({str(p):sha(p) for p in
            (Path(__file__),path,out/'scope.json',old/'prepared.json')})
        save(out/'prepared.json',prep)
        print('STAGED ATTRIBUTION',cohort,matched)


if __name__=='__main__':
    main()
