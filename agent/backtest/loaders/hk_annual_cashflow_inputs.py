"""Verify ordinary shares from official HKEX month-end securities returns."""

from __future__ import annotations

import re

ISSUED = re.compile(
    r"\bII\.\s*Movements in Issued (?:Share Capital|Shares(?: and/or Treasury Shares)?)\b",
    re.IGNORECASE,
)
NEXT = re.compile(r"\bIII\.\s*Details of Movements in Issued", re.IGNORECASE)
CLASS = re.compile(r"\b\d+\.\s*Class of shares\s+", re.IGNORECASE)
CODE = re.compile(r"Stock code(?: \(if listed\))?\s*:?[ ]*(\d{1,5})\b", re.IGNORECASE)
CLOSING = re.compile(
    r"Balance at close of the month\s+((?:[0-9][\d,]*|N/A|NIL)(?:\s+(?:[0-9][\d,]*|N/A|NIL))*)",
    re.IGNORECASE,
)


def _closing_balances(text: str) -> list[list[int | None]]:
    rows = []
    for match in CLOSING.finditer(text):
        rows.append([
            None if value.upper() == "N/A" else 0 if value.upper() == "NIL"
            else int(value.replace(",", ""))
            for value in match[1].split()
        ])
    return rows


def parse_december_ordinary_shares(text: str, *, symbol: str, fiscal_year: int) -> dict:
    """Read the exact issued ordinary share count, retaining treasury separately.

    The caller must bind the document to HKEX stock identity and publication
    metadata. The legacy form may omit a stock code in its issued section.
    """
    code = symbol.removesuffix(".HK")
    if not code.isdigit() or len(code) != 4 or not 1900 <= fiscal_year <= 2100:
        raise ValueError("Invalid HK symbol or fiscal year")
    text = " ".join(text.split())
    period = re.search(
        rf"For the month ended[^\d]{{0,50}}(?:31/12/{fiscal_year}|31 December {fiscal_year}"
        rf"|December 31,? {fiscal_year})\b", text, re.IGNORECASE,
    )
    if period is None:
        # The old template inserts the date format itself before the value.
        period = re.search(rf"For the month ended\s*\(dd/mm/yyyy\)\s*:\s*31/12/{fiscal_year}\b",
                           text,re.IGNORECASE)
    if period is None:
        raise ValueError("December statement period not verified")
    start = ISSUED.search(text)
    end = NEXT.search(text, start.end()) if start else None
    if start is None or end is None:
        raise ValueError("Issued share section not found")
    section = text[start.end():end.start()]
    classes = list(CLASS.finditer(section))
    if classes:
        valid = []
        for i, header in enumerate(classes):
            block = section[header.end():classes[i+1].start() if i+1<len(classes) else len(section)]
            rows = _closing_balances(block)
            if not any(any(v for v in r) for r in rows):
                continue
            found = CODE.search(block)
            if not block.casefold().startswith("ordinary shares") or found is None or int(found[1])!=int(code):
                raise ValueError("An additional or unmatched class has a positive balance")
            if len(rows)!=1:
                raise ValueError("Ambiguous current share balance")
            valid.append((block,rows[0]))
        if len(valid)!=1:
            raise ValueError("Exactly one positive listed ordinary class is required")
        block, row = valid[0]
        if "excluding treasury shares" in block.casefold():
            if len(row)!=3 or any(v is None for v in row) or row[0]+row[1]!=row[2] or row[0]<=0:
                raise ValueError("Treasury and issued shares do not reconcile")
            outstanding,treasury,issued=row
        else:
            if len(row)!=1 or not row[0]:
                raise ValueError("Ambiguous issued share units")
            issued,treasury,outstanding=row[0],None,None
    else:
        if "ordinary shares" not in section.casefold():
            raise ValueError("Legacy section lacks an ordinary share column")
        rows = _closing_balances(section)
        if len(rows)!=1 or not rows[0] or not rows[0][0] or any(rows[0][1:]):
            raise ValueError("Legacy issued share balance has other classes or is ambiguous")
        authorized_codes={int(m[1]) for m in CODE.finditer(text[:start.start()])}
        if authorized_codes and authorized_codes!={int(code)}:
            raise ValueError("Legacy authorized section has conflicting codes")
        issued,treasury,outstanding=rows[0][0],None,None
    return dict(issued_ordinary_shares=issued,treasury_shares=treasury,
                disclosed_ex_treasury_shares=outstanding)
