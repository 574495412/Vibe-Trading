"""Share identical, sealed OHLCV artifacts without removing any paths."""
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
STUDIES = ['industry_peer_native_20261111_v1','equity_residual_volatility_native_20261111_v1',
           'residual_ff3_native_20261111_v1','hk_annual_quality_native_20261111_v1',
           'multifactor_validation_20261111_v1','filing_window_calibration_native_20261111_v1',
           'early_corporate_actions_followup_20261111_v1']
HERE=Path(__file__).resolve().parent


def main():
    sizes=defaultdict(list)
    for name in STUDIES:
        study=ROOT/'agent'/'research'/name
        assert (study/'completion.json').is_file(),name
        for path in (study/'runtime').glob('*/runs/*/artifacts/ohlcv_*.csv'):
            if path.is_symlink():
                continue
            stat=path.stat()
            sizes[path.name,stat.st_size].append((path,stat))
    links=[]
    used=0
    for group in sizes.values():
        if len({s.st_ino for p,s in group})<2:
            continue
        seen={}
        inodes={}
        for path,st in group:
            if st.st_ino not in inodes:
                inodes[st.st_ino]=hashlib.sha256(path.read_bytes()).hexdigest()
            digest=inodes[st.st_ino]
            if digest not in seen:
                seen[digest]=(path,st.st_ino)
                continue
            other,inode=seen[digest]
            if inode==st.st_ino:
                continue
            assert path.stat().st_ino==st.st_ino and other.stat().st_ino==inode
            temp=path.with_suffix('.byte-equal-link')
            os.link(other,temp)
            os.replace(temp,path)
            links.append([str(path.relative_to(ROOT)),str(other.relative_to(ROOT)),digest])
            used+=st.st_size
    (HERE/'storage_reuse.json').write_text(json.dumps(dict(paths_relinked=len(links),logical_bytes_relinked=used,
        byte_content_unchanged=True,links=links),indent=2)+'\n')
    print(len(links),'exact duplicate paths relinked')


if __name__=='__main__':
    main()
