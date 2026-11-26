"""Inventory a declared SEC Item 8.01 source class before policy classification.

Local native input extension. Item 8.01 means 'Other Events', not a policy
event, sentiment, complete media coverage, or a new independent stock alpha.
No source download, price read, score, return, or portfolio calculation.
"""
from __future__ import annotations

from datetime import date
import re

import pandas as pd

from backtest.loaders.historical_events import _utc
from backtest.loaders.sec_material_agreements import _items
from backtest.loaders.sec_nt_filings import build_nt_corpus


def build_policy_disclosure_inventory(submissions, archives, *, cik,
                                      coverage_start, coverage_end):
    """Enumerate original/uncertain/amended candidates without selecting winners.

    The existing native SEC owner validates issuer identity, parallel columns,
    declared historical references, counts, and date bounds. Every occurrence
    of a candidate accession participates in conflict checks. Identical copies
    are one candidate; conflicting excluded forms/items do not erase it.

    Valid original metadata is only ready for source review. The original
    document and exact issuer/policy association must still be admitted through
    ``issuer_policy_news_at``. Amendments require explicit version linkage;
    they are never silently discarded or counted as fresh policy events.
    """
    support = build_nt_corpus(submissions, archives, cik=cik,
                              coverage_start=coverage_start,
                              coverage_end=coverage_end)
    tables = [('recent', submissions['filings']['recent']), *sorted(archives.items())]
    groups = {}
    for _, table in tables:
        size = len(table['form'])
        if not isinstance(table.get('items'), list) or len(table['items']) != size:
            raise ValueError('Parallel explicit SEC item metadata required')
        for i, accession in enumerate(table['accessionNumber']):
            fields = tuple(table[key][i] for key in
                           ('form', 'filingDate', 'acceptanceDateTime', 'primaryDocument', 'items'))
            if any(value is not None and not isinstance(value, str) for value in fields):
                raise ValueError('Scalar string/null filing metadata required')
            groups.setdefault(accession, set()).add(fields)

    chunks = [dict(chunk) for chunk in support['chunks']]
    for chunk in chunks:
        # Keep conflicting observed dates inside the uncertainty interval too.
        table = archives.get(chunk['name'])
        if table and table['filingDate']:
            chunk['start'] = min(chunk['start'], min(table['filingDate']))
            chunk['end'] = max(chunk['end'], max(table['filingDate']))

    candidates = []
    original_excluded = 0
    for accession, versions in sorted(groups.items()):
        relevant = [v for v in versions if v[0] in {'8-K', '8-K/A'}
                    and coverage_start <= v[1] <= coverage_end]
        potential = any(_items(v[4]) is None or '8.01' in _items(v[4]) for v in relevant)
        if not potential:
            original_excluded += sum(v[0] == '8-K' for v in relevant)
            continue
        for form, filed, accepted, document, raw_items in sorted(relevant, key=repr):
            items = _items(raw_items)
            reasons = []
            if len(versions) != 1:
                reasons.append('conflicting_accession_versions')
            if items is None:
                reasons.append('unknown_item_classification')
            elif '8.01' not in items:
                # A conflicting non-target version remains explicit evidence.
                reasons.append('conflicting_non_target_version')
            if form == '8-K/A':
                reasons.append('amendment_requires_version_link')
            published = available = None
            try:
                clock = _utc([accepted], 'acceptance')[0]
                if clock.tz_convert('America/New_York').date() != date.fromisoformat(filed):
                    reasons.append('acceptance_date_conflict')
                else:
                    published = clock.isoformat()
                    available = (clock + pd.Timedelta(hours=1)).isoformat()
            except (TypeError, ValueError):
                reasons.append('unknown_acceptance')
            # Reject directory traversal, query strings, and inferred filenames.
            valid_document = (isinstance(document, str)
                              and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:htm|html|txt)', document,
                                               flags=re.IGNORECASE)
                              and '..' not in document)
            if not valid_document:
                reasons.append('unknown_primary_document')
            url = (f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/'
                   f'{accession.replace("-", "")}/{document}') if valid_document else None
            candidates.append(dict(
                cik=cik, accession=accession, form=form, filing_date=filed,
                accepted_source=accepted, published_at=published,
                modeled_available_at=available, primary_document=document,
                source_url=url, items=raw_items,
                co_earnings=None if items is None else '2.02' in items,
                ready_for_source_review=not reasons, reasons=reasons,
                policy_association_admitted=False,
            ))
    return dict(
        cik=cik, coverage_start=coverage_start, coverage_end=coverage_end,
        source_rows=support['source_rows'], chunks=chunks,
        declared_archives_complete=all(chunk['status'] == 'complete' for chunk in chunks),
        candidates=candidates, excluded_original_non_target_rows=original_excluded,
        metadata_class='SEC 8-K Item 8.01 Other Events; not classified policy news',
        clock_contract='acceptance+1h modeled processing; no historical first-seen certification',
        historical_first_seen_certified=False, continuous_news_coverage=False,
        new_policy_events_certified=0,
    )
