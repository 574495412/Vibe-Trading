# Public stock-level return pairing: source audit

Date checked: 2026-11-03 Asia/Shanghai. This is a source-access and schema
audit; no return values, signal ICs, strategy performance, or factor choices
were calculated. Result: **no independently admitted public PERMNO return
panel identified from the sources below**. This does not prove none exists.

## Gu, Kelly and Xiu authors' firm characteristics

The authors' [datashare archive](https://dachxiu.chicagobooth.edu/download/datashare.zip)
is accessible without a login. We used HTTP ranges and Python `zipfile` to
inspect its central directory and to extract only `readme.txt`; the 1,555,896,289
byte ZIP and the 3,836,202,174-byte uncompressed CSV were **not** downloaded
in full. The archive contains `datashare.csv`, `readme.txt`, and two macOS
metadata entries, no separate return file. The retrieved readme is 1,215 bytes,
SHA-256 `19d34649c4fae0528edc9a9f06a4278b0f3202706edb6ed4a8cfe15e5d9e4c2a`,
saved only under ignored `data/gkx_source/`. On retrieval the ZIP server
reported ETag `"5cbd17e1-64bb36a4b9bde"` and Last-Modified 2026-02-26;
neither is a content hash or an immutable version. The readme itself is dated
April 2019 and explicitly says CRSP returns are not included, directing users
to WRDS. It describes 94 characteristics, PERMNO, date, SIC2 and lagging.

The readme describes a different date convention for its lagged signals than
[OpenSourceAP's end-of-month signal convention](https://www.openassetpricing.com/faq/).
It cannot be substituted for next-month returns. The
[authors' paper](https://www.nber.org/papers/w25398) discusses a historical
sample through 2016; no coverage or timing has been inferred from the CSV
itself, which was not opened. The original readme states copyright and asks
for attribution; no general-purpose license for the archive was established.

Recheck the readme and ZIP directory using the already isolated environment
from `open_source_ap_audit/README.md`:

```sh
agent/research/high_quality_factors/data/open_source_ap/.venv/bin/python - <<'PY'
import fsspec, hashlib, zipfile
url = 'https://dachxiu.chicagobooth.edu/download/datashare.zip'
with fsspec.open(url, 'rb', block_size=1048576) as source:
    archive = zipfile.ZipFile(source)
    print([(entry.filename, entry.file_size) for entry in archive.infolist()])
    readme = archive.read('readme.txt')
    print('readme sha256:', hashlib.sha256(readme).hexdigest())
    print(readme.decode('utf-8'))
PY
```

Remote archive bytes can change; hash the extracted readme and preserve the
local snapshot before drawing conclusions. The CSV has not been inspected, so
the conclusion on CRSP returns is specifically the authors' readme statement.

## Other sources

- [JKP Global Factor Data](https://jkpfactors.com/data) offers aggregated
  factor and portfolio returns for direct download, but says stock-level
  returns and characteristics are available through a WRDS subscription. Its
  [code documentation](https://github.com/bkelly-lab/jkp-data) says the authors
  do not distribute WRDS, CRSP, Compustat or IBES data. Portfolio returns
  cannot be joined to OpenSourceAP securities to reconstruct a stock panel.
- [Tidy Finance factor library](https://huggingface.co/datasets/tidy-finance/factor-library)
  documents an MIT-licensed aggregate portfolio-return dataset. Its data card
  says it contains aggregate portfolio returns only; producing it from source
  requires CRSP and Compustat access. Its
  [WRDS download interface](https://github.com/tidy-finance/r-tidyfinance)
  requires credentials and appropriate underlying access. Pseudo data in the
  library is synthetic, not a substitute for observed stock returns.
- A public [GitHub research replication package](https://github.com/SamaySuratwala/UNC-Kenan-Flagler-2026-Undergrad-Alpha-Comp-Patent-Moat-Index)
  says it includes CRSP monthly and delisting files, but also says CRSP data is
  licensed and that reusers must verify their own terms with WRDS/CRSP. The
  uploader's permission to make the file available and our use rights were
  not established. We did not download the files or infer their coverage,
  quality, or contents from the README.

The lack of an admitted pairing source does not invalidate the downloaded
OpenSourceAP characteristics; it limits what can be inferred from them. The
original daily next-open cash-account contract additionally needs historical
identity, prices, execution status and corporate-action evidence, none of
which follows from a monthly PERMNO return column alone.
