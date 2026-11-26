"""Bounded one-host public original-file capture with exact-byte gzip storage."""

from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/"agent"))
from backtest.loaders._http import throttled_get
from backtest.loaders.finra_short_volume import parse_consolidated_daily


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix+".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n")
    os.replace(temp, path)


def main():
    runtime = HERE/"runtime"
    assert not (runtime/"capture_process.json").exists(), "Inspect existing process/terminal; never silently restart"
    protocol,plan = read(HERE/"protocol.json"),read(HERE/"capture_plan.json")
    process = dict(pid=os.getpid(),started_at=datetime.now(timezone.utc).isoformat(),
        protocol_sha256=sha(HERE/"protocol.json"),plan_sha256=sha(HERE/"capture_plan.json"),
        owner_hashes={str(f):sha(f) for f in [Path(__file__),ROOT/"agent/backtest/loaders/finra_short_volume.py",ROOT/"agent/backtest/loaders/_http.py"]})
    save(runtime/"capture_process.json",process)
    for name,digest in protocol["inputs"].items():
        assert sha(name)==digest,name
    probe=HERE.parent/"finra_short_volume_probe_native_20261112_v1/dataset_receipts.json"
    reuse={r["url"]:r for r in read(probe)}
    outcomes=[];counts=Counter();began=time.monotonic()

    def progress(status):
        save(runtime/"capture_progress.json",dict(status=status,pid=os.getpid(),updated_at=datetime.now(timezone.utc).isoformat(),
            completed=len(outcomes),total=len(plan["source_sessions"]),counts=dict(counts),elapsed_seconds=time.monotonic()-began,
            free_bytes=shutil.disk_usage(HERE).free))

    progress("running")
    try:
        for day in plan["source_sessions"]:
            for name,digest in process["owner_hashes"].items():
                assert sha(name)==digest,"Source drift during capture"
            assert shutil.disk_usage(HERE).free >= protocol["capture"]["minimum_free_bytes"],"Source resource floor"
            url=protocol["capture"]["source_url_template"].replace("{YYYYMMDD}",day.replace("-",""))
            folder=runtime/"days"/day;folder.mkdir(parents=True,exist_ok=False)
            attempts=[];admitted=False
            for attempt in range(1,3):
                receipt=dict(trade_date=day,url=url,attempt=attempt,requested_at=datetime.now(timezone.utc).isoformat(),status=None,complete=False)
                data=bytearray();transport_error=False
                if url in reuse:
                    source=reuse[url]
                    assert source["status"]==200 and source["complete"] and sha(source["path"])==source["sha256"]
                    data.extend(Path(source["path"]).read_bytes())
                    receipt.update(status=200,complete=True,returned_url=url,reused_from=source["path"],new_gets=0)
                else:
                    response=None
                    try:
                        response=throttled_get(url,host_key="cdn.finra.org",min_interval=1.0,timeout=(5,20),stream=True)
                        receipt.update(status=response.status_code,returned_url=response.url)
                        for chunk in response.iter_content(65536):
                            data.extend(chunk)
                            if len(data)>protocol["capture"]["maximum_bytes"]:
                                break
                        else:
                            receipt["complete"]=True
                    except requests.RequestException as error:
                        receipt["transport_error"]=f"{type(error).__name__}: {error}"
                        transport_error=True
                    finally:
                        if response is not None:response.close()
                raw=bytes(data)
                storage=folder/f"attempt{attempt}.raw.gz"
                storage.write_bytes(gzip.compress(raw,mtime=0))
                assert gzip.decompress(storage.read_bytes())==raw
                receipt.update(bytes=len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),storage_path=str(storage),storage_sha256=sha(storage))
                restriction=receipt["status"] in (403,429)
                if receipt["status"]==200 and receipt["complete"] and receipt.get("returned_url")==url:
                    try:
                        parsed=parse_consolidated_daily(raw,trade_date=day)
                        receipt.update(admitted=True,source_rows=parsed["source_rows"],volume_schema=parsed["volume_schema"],available_at=parsed["available_at"])
                        admitted=True
                    except Exception as error:
                        receipt["admission_error"]=f"{type(error).__name__}: {error}"
                        restriction |= any(s in raw[:8192].lower() for s in [b"access denied",b"accessdenied",b"captcha",b"request blocked"])
                attempts.append(receipt)
                save(folder/"attempts.json",attempts)
                if restriction:
                    raise RuntimeError("Source restriction;stop,no retry or identity rotation")
                if admitted or not transport_error or attempt==2:
                    break
                time.sleep(2)
            outcome=dict(trade_date=day,admitted=admitted,attempts=attempts)
            outcomes.append(outcome);counts["admitted" if admitted else "unknown"]+=1
            save(folder/"result.json",outcome)
            progress("running")
        save(runtime/"capture_results.json",outcomes)
        save(runtime/"capture_terminal.json",dict(status="complete",pid=os.getpid(),finished_at=datetime.now(timezone.utc).isoformat(),
            completed=len(outcomes),total=len(plan["source_sessions"]),counts=dict(counts),all_planned_days_attempted=True))
        progress("complete")
    except BaseException as error:
        save(runtime/"capture_terminal.json",dict(status="failed",pid=os.getpid(),finished_at=datetime.now(timezone.utc).isoformat(),
            completed=len(outcomes),total=len(plan["source_sessions"]),counts=dict(counts),error=f"{type(error).__name__}: {error}"))
        progress("failed")
        raise


if __name__=="__main__":
    main()
