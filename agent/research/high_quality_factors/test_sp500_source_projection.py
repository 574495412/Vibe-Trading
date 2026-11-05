"""Synthetic, adversarial checks for a full-source projection, not a backtest."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from research.high_quality_factors.sp500_source_projection import SOURCE_NAMES, project
from research.high_quality_factors.verify_sp500_source_projection import verify


@pytest.fixture
def source(tmp_path):
    import datetime
    timestamps = pa.array([datetime.datetime(2005, 1, 3), datetime.datetime(2005, 1, 3),
                           datetime.datetime(2005, 1, 4), datetime.datetime(2005, 1, 5)], type=pa.timestamp("us"))
    symbols = pa.array(["A", "A", "B", "C"], type=pa.large_string())
    # Deliberately retain a valid NaN, an actual null and negative zero.
    values = pa.array([1., float("nan"), None, -0.], type=pa.float64(), from_pandas=False)
    table = pa.Table.from_arrays([timestamps, symbols, *([values] * 8),
                                  pa.array(["one", "one", "two", None], type=pa.string())],
                                 names=SOURCE_NAMES).replace_schema_metadata({b"source": b"synthetic-schema"})
    path = tmp_path / "source.parquet"
    pq.write_table(table, path, row_group_size=2)
    return path


def _make_projection(tmp_path, source):
    digest = sha256(source.read_bytes()).hexdigest()
    out = tmp_path / "projected.parquet"
    result = project(source, out, expected_sha=digest)
    receipt = tmp_path / "producer.json"
    receipt.write_text(json.dumps(result))
    return out, receipt, digest


def test_preserves_every_row_duplicate_null_nan_negative_zero_and_schema(tmp_path, source):
    out, receipt, digest = _make_projection(tmp_path, source)
    result = verify(source, out, receipt, expected_sha=digest)
    assert result["status"] == "NOT_ADMITTED"
    assert result["verification"] == "EXACT_SOURCE_ROW_CORRESPONDENCE"
    assert result["rows"] == 4 and result["row_groups"] == 2 and result["columns"] == 11
    table = pq.read_table(out)
    assert table["provider_ticker"].to_pylist()[:2] == ["A", "A"]
    values = table["provider_open"].combine_chunks()
    assert not values.is_null()[1].as_py() and np.isnan(values[1].as_py())
    assert values.is_null()[2].as_py() and np.signbit(values[3].as_py())
    assert table.schema.metadata is None
    with pytest.raises(FileExistsError):
        project(source, out, expected_sha=digest)


@pytest.mark.parametrize("mutation", ["value", "null_to_nan", "nan_payload", "signed_zero", "row_order"])
def test_independent_verifier_rejects_altered_values_even_if_file_hash_is_rewritten(tmp_path, source, mutation):
    out, receipt_path, digest = _make_projection(tmp_path, source)
    table = pq.read_table(out)
    if mutation == "row_order":
        table = table.take(pa.array([1, 0, 2, 3]))
    else:
        values = [1., float("nan"), None, -0.]
        if mutation == "value":
            values[0] = 1.25
        elif mutation == "null_to_nan":
            values[2] = float("nan")
        elif mutation == "nan_payload":
            values[1] = np.array([0x7ff8000000000002], dtype=np.uint64).view(np.float64)[0]
        else:
            values[3] = 0.
        index = table.column_names.index("provider_open")
        table = table.set_column(index, table.schema.field(index), pa.array(values, type=pa.float64(), from_pandas=False))
    pq.write_table(table, out, row_group_size=2)
    receipt = json.loads(receipt_path.read_text())
    receipt["projected"] = {"sha256": sha256(out.read_bytes()).hexdigest(), "bytes": out.stat().st_size}
    receipt_path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="source value, null or floating bits differ"):
        verify(source, out, receipt_path, expected_sha=digest)


def test_wrong_source_hash_and_symlink_are_rejected(tmp_path, source):
    with pytest.raises(ValueError, match="SHA-256"):
        project(source, tmp_path / "bad.parquet", expected_sha="0" * 64)
    alias = tmp_path / "alias"
    alias.symlink_to(source)
    with pytest.raises((OSError, ValueError)):
        project(alias, tmp_path / "bad2.parquet", expected_sha=sha256(source.read_bytes()).hexdigest())


def test_fresh_process_independently_verifies_projection(tmp_path, source):
    out, receipt, digest = _make_projection(tmp_path, source)
    script = ("from research.high_quality_factors.verify_sp500_source_projection import verify; "
              "import sys; r=verify(sys.argv[1],sys.argv[2],sys.argv[3],expected_sha=sys.argv[4]); "
              "print(r['verification'],r['rows'])")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    result = subprocess.run([sys.executable, "-c", script, str(source), str(out), str(receipt), digest],
                            env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "EXACT_SOURCE_ROW_CORRESPONDENCE 4"
