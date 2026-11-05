"""Extract dated HKEX underlying lot snapshots, preserving their limited time coverage."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import pdfplumber
import pypdfium2
from PIL import Image, ImageDraw


DOCS = {
    "EQD_12_23": ("2023-12-11", "2024-01-02"),
    "EQD_02_25": ("2025-02-28", "2025-03-17"),
    "EQD_14_25": ("2025-09-09", "2025-09-19"),
    "EQD_20_25": ("2025-12-10", "2026-01-02"),
    "EQD_01_26": ("2026-01-09", "2026-01-19"),
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(root, current_rules):
    root, current_rules = Path(root).resolve(), Path(current_rules).resolve()
    rules = json.loads(current_rules.read_text())
    expected = {x["symbol"]: x["board_lot"] for x in rules["symbols"] if x["symbol"] != "2800.HK"}
    observations = []
    for name, (publication, effective) in DOCS.items():
        path = root / "raw" / f"{name}.pdf"
        receipt = json.loads((root / "raw" / f"{name}.receipt.json").read_text())
        if receipt["http_status"] != 200 or sha(path) != receipt["sha256"]:
            raise ValueError("Original response differs from download receipt")
        seen = set()
        crops = []
        renderer = pypdfium2.PdfDocument(str(path))
        with pdfplumber.open(path) as doc:
            for page_index, page in enumerate(doc.pages):
                raster = None
                for table in page.find_tables():
                    # Some circulars draw extra grid fragments inside header cells.
                    # Preserve original row indexes/geometry but remove empty spacer
                    # cells; require all populated rows to retain the expected schema.
                    raw_rows = table.extract()
                    if raw_rows and len(raw_rows[0]) in (6, 7):
                        rows = [[(c or "").strip() for c in row] for row in raw_rows]
                        for index, row in enumerate(rows):
                            if row[0].isdigit() and row[1].isdigit() and not row[2]:
                                fragments = []
                                for adjacent in (index - 1, index + 1):
                                    if 0 <= adjacent < len(raw_rows):
                                        other = raw_rows[adjacent]
                                        if not other[0] and not other[1] and other[2]:
                                            fragments.append(other[2].strip())
                                if not fragments:
                                    raise ValueError("Missing company identity in a populated table row")
                                row[2] = " ".join(fragments)
                    else:
                        rows = [[c.strip() for c in row if c is not None and c.strip()]
                                for row in raw_rows]
                    if not rows or len(rows[0]) not in (6, 7) or rows[0][0] != "No.":
                        continue
                    ncols = len(rows[0])
                    if "Contract" not in (rows[0][4] or ""):
                        continue
                    if ncols == 7 and "No. of" not in (rows[0][5] or ""):
                        continue
                    header_added = False
                    for row_index, row in enumerate(rows):
                        if len(row) != ncols:
                            continue
                        code = (row[1] or "").strip()
                        if not code.isdigit():
                            continue
                        symbol = f"{int(code):04d}.HK"
                        if symbol not in expected:
                            continue
                        contract = Decimal(row[4].replace(",", ""))
                        lots = Decimal(row[5].replace(",", "")) if ncols == 7 else Decimal(1)
                        board_lot = contract / lots
                        if board_lot != board_lot.to_integral_value() or lots <= 0:
                            raise ValueError("Nonintegral or invalid inferred board lot")
                        if symbol in seen:
                            raise ValueError(f"Duplicate target stock: {name} {symbol}")
                        seen.add(symbol)
                        observations.append({"document": name, "document_date": publication,
                                             "list_effective_from": effective, "symbol": symbol,
                                             "source_name": row[2].replace("\n", " "), "hkats_code": row[3],
                                             "contract_shares": int(contract), "board_lots_per_contract": int(lots),
                                             "derived_underlying_board_lot": int(board_lot),
                                             "matches_current_scenario_lot": int(board_lot) == expected[symbol],
                                             "page": page_index + 1, "pdf_sha256": receipt["sha256"],
                                             "url": receipt["url"], "captured_at_utc": receipt["received_at_utc"]})
                        if raster is None:
                            raster = renderer[page_index].render(scale=1.6).to_pil()
                        indexes = ([0, 1] if not header_added else []) + [row_index]
                        for index in indexes:
                            # Keep original table headers and cell geometry alongside each row.
                            boxes = [x for x in table.rows[index].cells if x is not None]
                            if index == row_index and len(raw_rows[index]) == ncols and not raw_rows[index][2]:
                                for adjacent in (index - 1, index + 1):
                                    if 0 <= adjacent < len(raw_rows):
                                        other = raw_rows[adjacent]
                                        if not other[0] and not other[1] and other[2]:
                                            boxes.extend(x for x in table.rows[adjacent].cells if x is not None)
                            bbox = (min(x[0] for x in boxes), min(x[1] for x in boxes),
                                    max(x[2] for x in boxes), max(x[3] for x in boxes))
                            crops.append((f"{name}, PDF page {page_index + 1}",
                                          raster.crop(tuple(round(x * 1.6) for x in bbox))))
                        header_added = True
        if seen != set(expected):
            raise ValueError(f"Missing cohort members in {name}: {set(expected) - seen}")
        width = max(im.width for _, im in crops) + 24
        height = sum(im.height + 24 for _, im in crops) + 16
        sheet = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(sheet)
        y = 8
        for label, crop in crops:
            draw.text((12, y), label, fill="black")
            sheet.paste(crop, (12, y + 18))
            y += crop.height + 24
        sheet.save(root / "pages" / f"{name}_cohort_rows.png")
    result = {"verified_at_utc": datetime.now(timezone.utc).isoformat(),
              "status": "DATED_PRIMARY_SNAPSHOTS_RECONCILED_NOT_CONTINUOUS_HISTORY",
              "observations": observations, "verified_cells": len(observations),
              "all_match_current_scenario": all(x["matches_current_scenario_lot"] for x in observations),
              "current_rules_path": str(current_rules), "current_rules_sha256": sha(current_rules),
              "verifier_sha256": sha(__file__), "earliest_document_effective_date": min(v[1] for v in DOCS.values()),
              "covers_entire_2025_2026_window": False, "continuous_rule_validity_certified": False,
              "historical_execution_or_forward_accounts_modified": False,
              "limits": ["Document date/effective date are source statements; actual capture occurred now.",
                         "Contract shares are divided by the number of underlying board lots; not confused with warrant lot sizes.",
                         "No interpolation or assumption of no intermediate changes is certified by these snapshots.",
                         "These records support quantity-rule review only, not source-action completeness or economic admission."],
              "orders_enabled": False, "promotion": "NOT_PROMOTED"}
    (root / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"snapshots": len(DOCS), "cohort_cells": len(observations),
                      "all_match": result["all_match_current_scenario"], "full_history_certified": False}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("current_rules")
    args = parser.parse_args()
    run(args.directory, args.current_rules)
