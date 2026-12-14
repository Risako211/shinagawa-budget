"""data/*.json と検算の結果を index.html の <script id="..."> に埋め込む。
使い方: python3 tools/embed.py（tools/check.py の最後でも呼ばれる）
index.html はデータを埋め込んであるので、ダブルクリックでも開けます。"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
NAMES = ['rev_kan', 'rev_kou', 'rev_kikin', 'exp_kan', 'exp_kou', 'projects', 'population', 'tokkai']


def block(tag_id, js):
    return f'<script id="{tag_id}">{js}</script>'


def embed(tag_id, js, html):
    new = block(tag_id, js)
    pat = rf'<script id="{tag_id}">.*?</script>'
    if re.search(pat, html, flags=re.S):
        return re.sub(pat, lambda m: new, html, count=1, flags=re.S)
    raise SystemExit(f'index.html に <script id="{tag_id}"> が見つかりません')


def main(checks=None):
    p = ROOT / 'index.html'
    html = p.read_text(encoding='utf-8')
    data = {n: json.load(open(ROOT / 'data' / f'{n}.json', encoding='utf-8')) for n in NAMES}
    html = embed('budget-data', 'dash._load(' + json.dumps(data, ensure_ascii=False) + ');', html)
    if (ROOT / 'data' / 'compare.json').exists():
        cmp = json.load(open(ROOT / 'data' / 'compare.json', encoding='utf-8'))
        html = embed('cmp-data', 'window.KM_CMP = ' + json.dumps(cmp, ensure_ascii=False) + ';', html)
    if checks is None and (ROOT / 'data' / 'checks.json').exists():
        checks = json.load(open(ROOT / 'data' / 'checks.json', encoding='utf-8'))
    if checks is not None:
        html = embed('check-data', 'window.KM_CHECKS = ' + json.dumps(checks, ensure_ascii=False) + ';', html)
    p.write_text(html, encoding='utf-8')
    print('index.html にデータを埋め込みました')


if __name__ == '__main__':
    main()
