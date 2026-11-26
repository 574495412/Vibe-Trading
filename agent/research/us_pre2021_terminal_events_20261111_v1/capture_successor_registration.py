"""Follow the actual 8-K12B succession filing found in the HFC child index."""
from capture_filings import capture
from common import HERE, read, save


def main():
    out = HERE / "runtime/successor_registration_v1"
    out.mkdir(exist_ok=False)
    source = read(HERE / "runtime/prior_notices_v1/0001915657.json")["filings"]["recent"]
    rows = []
    for i, day in enumerate(source["filingDate"]):
        if "2022-03-14" <= day <= "2022-03-15" and source["form"][i] == "8-K12B":
            filing = {k:v[i] for k,v in source.items() if isinstance(v,list) and len(v)>i}
            acc = filing["accessionNumber"].replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/1915657/{acc}/{filing['primaryDocument']}"
            row = capture(out,"DINO_8K12B",url)
            row.update(SEC_filing=filing,form_selection_extension="Include actual successor-registration 8-K12B, not only 8-K")
            rows.append(row)
            save(out / "receipts.json", rows)
    assert len(rows) == 1 and rows[0]["status"] == "captured"
    print("SUCCESSOR_REGISTRATION_CAPTURED",rows[0]["SEC_filing"]["acceptanceDateTime"],flush=True)


if __name__ == "__main__": main()
