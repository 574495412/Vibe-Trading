"""Pin public source bytes for audit; never execute remote project code."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import requests
from common import HERE, ROOT, save, sha


def main():
    out = HERE / 'runtime/sources_v1'; out.mkdir(parents=True, exist_ok=False)
    sources = [
        ('stockviz_readme.md', 'https://raw.githubusercontent.com/stockviz/blog/3f364caadc3931dc056be77ee49adaf7f06935aa/momentum/intraday-returns/README.md'),
        ('stockviz_backtest.R', 'https://raw.githubusercontent.com/stockviz/blog/3f364caadc3931dc056be77ee49adaf7f06935aa/momentum/intraday-returns/backtest.R'),
        ('stockviz_paper_summary.md', 'https://raw.githubusercontent.com/stockviz/blog/3f364caadc3931dc056be77ee49adaf7f06935aa/momentum/intraday-returns/day_night_momentum_paper_summary.md'),
        ('ovi_readme.md', 'https://raw.githubusercontent.com/brendanhan000/Overnight_vs_intraday/9284efe6d0baea68e9da47fdc37a1bdf00bb0ca9/README.md'),
        ('ovi_decomposition.py', 'https://raw.githubusercontent.com/brendanhan000/Overnight_vs_intraday/9284efe6d0baea68e9da47fdc37a1bdf00bb0ca9/ovi/core/decomposition.py'),
        ('author_slides.pdf', 'https://jacobslevycenter.wharton.upenn.edu/wp-content/uploads/2022/09/Bogousslavsky.pdf'),
        ('author_page.html', 'https://bogousslavsky.github.io/'),
        ('journal.html', 'https://doi.org/10.1093/rfs/hhag036'),
    ]
    receipt = []
    for name, url in sources:
        try:
            response = requests.get(url, timeout=30)
            row = {'url': url, 'final_url': response.url, 'status': response.status_code,
                   'observed_at': datetime.now(timezone.utc).isoformat()}
            path = out / name; path.write_bytes(response.content)
            row.update(path=str(path), sha256=sha(path), bytes=len(response.content))
            receipt.append(row); save(HERE / 'sources.json', receipt)
            print(name, response.status_code, len(response.content), flush=True)
        except requests.RequestException as exc:
            receipt.append({'url': url, 'error': type(exc).__name__}); save(HERE / 'sources.json', receipt)
            print(name, type(exc).__name__, flush=True)
    save(out / 'provenance.json', {'github_sources': [
        {'repo': 'stockviz/blog', 'commit': '3f364caadc3931dc056be77ee49adaf7f06935aa', 'license_api': None},
        {'repo': 'brendanhan000/Overnight_vs_intraday', 'commit': '9284efe6d0baea68e9da47fdc37a1bdf00bb0ca9', 'license_api': None}],
        'remote_code_executed': False, 'remote_source_copied_into_native_code': False,
        'full_manuscript_ssrn_browser_status': 403, 'source_role': 'Concept/code audit, not local profit evidence'})


if __name__ == '__main__':
    main()
