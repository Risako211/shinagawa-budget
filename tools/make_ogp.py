"""OGP画像（ogp.jpg）を作る。

index.html を開いてページと同じ計算結果（お金の流れ・総額）を取り出し、
tools/ogp_template.html に差し込んで 1200×630（2倍の解像度）で画像にする。
使い方: python3 tools/make_ogp.py [--no-stats] [--out パス]   （playwright が必要）
  --no-stats  右上の数字（予算の総額・区民1人あたり）を入れない
"""
import argparse
import asyncio
import json
import pathlib
from collections import defaultdict

from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
FUND_COLOR = {  # 一般財源はチームみらいのブランドカラー（ミントグリーン）
    '一般財源': '#64d8c6', '国・都の補助金など': '#56627a', '特別区債（借金）': '#d9826b', 'その他の特定財源': '#aab4b1',
}
LEFT_MERGE = {'譲与税・各種交付金': 'その他', 'その他の収入': 'その他'}
RIGHT_TOP = 5


async def page_data():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 1280, 'height': 900})
        await pg.goto((ROOT / 'index.html').as_uri())
        await pg.wait_for_function("window.dash && dash.data('c_flows').status === 'ok' && dash.data('c_summary').status === 'ok'")
        r = await pg.evaluate("""() => ({flows: dash.data('c_flows').data, summary: dash.data('c_summary').data[0],
            exp: dash.data('exp_kan').data, LEFT: km.LEFT, FUNDS: km.FUNDS})""")
        await b.close()
        return r


def build(r):
    funds = r['FUNDS']
    agg = defaultdict(float)
    right_tot = defaultdict(float)
    for f in r['flows']:
        if f['target'] in funds:
            agg[(LEFT_MERGE.get(f['source'], f['source']), f['target'])] += f['value']
        else:
            right_tot[f['target']] += f['value']
    top = [n for n, _ in sorted(right_tot.items(), key=lambda x: -x[1])[:RIGHT_TOP]]
    for f in r['flows']:
        if f['source'] in funds:
            agg[(f['source'], f['target'] if f['target'] in top else 'その他')] += f['value']
    links = [{'source': s, 'target': t, 'value': v} for (s, t), v in agg.items() if v > 0]
    left = []
    for n in r['LEFT']:
        m = LEFT_MERGE.get(n, n)
        if m not in left and any(l['source'] == m for l in links):
            left.append(m)
    left = [n for n in left if n != 'その他'] + (['その他'] if 'その他' in left else [])
    mids = [n for n in funds if any(l['target'] == n for l in links)]
    right = top + (['その他'] if any(l['target'] == 'その他' for l in links) else [])
    # 右の「その他」と左の「その他」が同じ名前になるので、右は「その他の款」と表示する
    for l in links:
        if l['source'] in funds and l['target'] == 'その他':
            l['target'] = 'その他の款'
    right = [('その他の款' if n == 'その他' else n) for n in right]
    left_main = {}
    for n in left:
        outs = [l for l in links if l['source'] == n]
        left_main[n] = max(outs, key=lambda l: l['value'])['target']
    s = r['summary']
    total = sum(float(e['amount']) for e in r['exp'])
    minsei = sum(float(e['amount']) for e in r['exp'] if e['kan'] == '民生費')
    pct = minsei / total * 100
    s['minsei_pct'] = round(pct, 1)
    s['minsei_label'] = f'約{round(pct / 10)}割'
    return {'summary': s, 'links': links, 'left': left, 'mids': mids, 'right': right,
            'fundColor': FUND_COLOR, 'leftMain': left_main, 'midLabel': {}}


async def render(data, out):
    html = (TOOLS / 'ogp_template.html').read_text(encoding='utf-8').replace('__DATA__', json.dumps(data, ensure_ascii=False))
    tmp = TOOLS / '_ogp_build.html'
    tmp.write_text(html, encoding='utf-8')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 1200, 'height': 630}, device_scale_factor=2)
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(tmp.as_uri())
        await pg.wait_for_function("document.body.dataset.ready === '1'", timeout=8000)
        await pg.evaluate('document.fonts.ready')
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=str(out), type='jpeg', quality=90)
        await b.close()
    tmp.unlink()
    if errs:
        raise SystemExit('OGPのページでエラー: ' + '; '.join(errs))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-stats', action='store_true')
    ap.add_argument('--out', default=str(ROOT / 'ogp.jpg'))
    a = ap.parse_args()
    d = build(asyncio.run(page_data()))
    d['showStats'] = not a.no_stats
    asyncio.run(render(d, a.out))
    print(a.out, 'を作りました', {k: d['summary'][k] for k in ('total_oku', 'per_capita_man', 'minsei_pct', 'minsei_label')})
    print('左', d['left'], '右', d['right'])
