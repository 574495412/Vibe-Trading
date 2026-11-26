"""Content-preserving hardlinks for immutable native artifacts, never account state."""
import hashlib
import os
from pathlib import Path


def digest(file):return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def deduplicate(files, known=None):
    known={} if known is None else known
    linked=0;saved=0
    for file in files:
        file=Path(file)
        if not file.is_file() or file.is_symlink() or file.stat().st_size<1024:continue
        key=(file.stat().st_size,digest(file),file.stat().st_mode&0o777)
        previous=known.get(key)
        if previous is None:known[key]=file;continue
        if os.path.samefile(previous,file):continue
        temp=file.with_name(file.name+'.identical-link')
        os.link(previous,temp);os.replace(temp,file)
        assert digest(file)==key[1]
        linked+=1;saved+=key[0]
    return known,{'files_linked':linked,'duplicate_logical_bytes':saved}


if __name__=='__main__':
    import json
    here=Path(__file__).resolve().parent;root=here.parents[2]
    campaigns=[here.parent/'hk_expansion_rd_20261107_v2',here.parent/'hk_lowrisk_capacity_rd_20261107_v3']
    free_before=os.statvfs(here).f_bavail*os.statvfs(here).f_frsize
    files=[file for campaign in campaigns for folder in (campaign/'runtime').rglob('artifacts') for file in folder.iterdir() if file.is_file()]
    known,receipt=deduplicate(files)
    receipt.update(free_before=free_before,free_after=os.statvfs(here).f_bavail*os.statvfs(here).f_frsize,
        original_paths_and_content_retained=True,scope='Immutable artifacts only; no configs, stores, code or source data rewritten')
    for campaign in campaigns:
        seal=json.loads((campaign/'native_artifact_seal.json').read_text())
        for file,expected in seal['files'].items():assert digest(campaign/file)==expected,file
    receipt['prior_native_artifact_seals_verified']=True
    (here/'storage_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(receipt)
