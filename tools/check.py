"""data/*.json を検算し、結果を data/checks.json に書いて index.html に埋め込む（「説明と出典」タブに表示）。
使い方: python3 tools/check.py（合わない項目があると、最後に終了コード1で止まる）
数字の元：品川区「令和8年度品川区各会計予算・事項別明細書」（第1条・第1表・総括）と「款別予算等の主な施策」"""
import json
import pathlib
import sys
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import embed  # noqa: E402

D = {n: json.load(open(ROOT / 'data' / f'{n}.json', encoding='utf-8')) for n in embed.NAMES}
TOTAL, TOTAL_PREV = 236914000, 234763000         # 第1条の総額と、総括の前年度予算額の合計
KOKUTO, SONOTA, IPPAN = 64645429, 25613684, 146654887  # 総括（歳出）の財源内訳の合計

checks = []


def check(group, label, got, want, fmt='{:,}千円', ref='予算書 '):
    ok = got == want
    detail = ('計算 ' + fmt.format(got) + '＝' + ref + fmt.format(want)) if ok else ('計算 ' + fmt.format(got) + '・' + (ref or '期待 ') + fmt.format(want))
    checks.append({'group': group, 'label': label, 'ok': ok, 'detail': detail})


G1 = '令和8年度 当初予算（一般会計）'
s = lambda rows, f='amount': sum(r[f] or 0 for r in rows)
check(G1, '歳入の款の合計＝予算書の総額（2,369億1,400万円）', s(D['rev_kan']), TOTAL)
check(G1, '歳出の款の合計＝予算書の総額', s(D['exp_kan']), TOTAL)
check(G1, '歳入の款の前年度額の合計＝前年度の総額（2,347億6,300万円）', s(D['rev_kan'], 'prev'), TOTAL_PREV)
check(G1, '歳出の款の前年度額の合計＝前年度の総額', s(D['exp_kan'], 'prev'), TOTAL_PREV)
check(G1, '歳出の財源内訳：国都支出金の合計＝総括の合計', s(D['exp_kan'], 'kenkoku'), KOKUTO)
check(G1, '歳出の財源内訳：その他の特定財源の合計＝総括の合計', s(D['exp_kan'], 'sonota'), SONOTA)
check(G1, '歳出の財源内訳：一般財源の合計＝総括の合計', s(D['exp_kan'], 'ippan'), IPPAN)
rk = {r['kan']: r['amount'] for r in D['rev_kan']}
check(G1, '国庫支出金＋都支出金＝歳出の国都支出金の合計', rk['国庫支出金'] + rk['都支出金'], KOKUTO)
bad = [r['kan'] for r in D['exp_kan'] if r['kenkoku'] + r['chihousai'] + r['sonota'] + r['ippan'] != r['amount']]
check(G1, '款ごとに、財源内訳の合計＝款の金額（9款）', 9 - len(bad), 9, '{}款')
for side, kan, kou in [('歳入', 'rev_kan', 'rev_kou'), ('歳出', 'exp_kan', 'exp_kou')]:
    d = defaultdict(int)
    for r in D[kou]:
        d[r['kan']] += r['amount']
    rows = [r for r in D[kan] if r['amount'] > 0]  # 0円の款（令和8年度の特別区債）は第1表に載らない
    n_ok = sum(1 for r in rows if d.get(r['kan'], 0) == r['amount'])
    check(G1, f'{side}：款ごとに、項の合計＝款の金額（第1表）', n_ok, len(rows), '{}款')
kikin = s([r for r in D['rev_kikin'] if '特別会計' not in r['fund']])
kou_kikin = next(r['amount'] for r in D['rev_kou'] if r['kou'] == '基金繰入金')
check(G1, '基金繰入金の内訳の合計＝17款1項 基金繰入金', kikin, kou_kikin)
check(G1, '基金繰入金・特別会計繰入金の合計＝17款 繰入金', s(D['rev_kikin']), rk['繰入金'])

G2 = '事業一覧（款別予算等の主な施策）'
P = D['projects']
check(G2, '事業の合計＝一般会計の総額', s(P), TOTAL)
dk, dq = defaultdict(int), defaultdict(int)
for p in P:
    dk[p['kan']] += p['amount']
    dq[(p['kan'], p['kou'])] += p['amount']
check(G2, '款ごとに、事業の合計＝款の金額（9款）', sum(1 for r in D['exp_kan'] if dk[r['kan']] == r['amount']), 9, '{}款')
check(G2, '項ごとに、事業の合計＝項の金額（26項）', sum(1 for r in D['exp_kou'] if dq[(r['kan'], r['kou'])] == r['amount']), len(D['exp_kou']), '{}項')
check(G2, '事業ID（P001〜）に重複がない', len({p['id'] for p in P}), len(P), '{}件', ref='')

G4 = '特別会計（4会計）'
TK = json.load(open(ROOT / 'data' / 'tokkai.json', encoding='utf-8'))
TK_TOTAL = {'国民健康保険事業会計': 34848795, '後期高齢者医療特別会計': 11937208, '介護保険特別会計': 29093249, '災害復旧特別会計': 1500000}  # 各会計予算の第1条
check(G4, '4会計それぞれ、歳入の款の合計＝第1条の総額', sum(1 for t in TK if s(t['rev']) == TK_TOTAL[t['name']]), 4, '{}会計')
check(G4, '4会計それぞれ、歳出の款の合計＝第1条の総額', sum(1 for t in TK if s(t['exp']) == TK_TOTAL[t['name']]), 4, '{}会計')
check(G4, '4会計それぞれ、歳入と歳出の前年度額の合計が一致', sum(1 for t in TK if s(t['rev'], 'prev') == s(t['exp'], 'prev')), 4, '{}会計')
kuri_ippan = next(p['amount'] for p in D['projects'] if p['name'] == '国民健康保険事業会計繰出金') + \
    next(p['amount'] for p in D['projects'] if p['name'] == '後期高齢者医療特別会計繰出金') + \
    next(p['amount'] for p in D['projects'] if p['name'] == '介護保険特別会計繰出金')
check(G4, '一般会計の繰出金（3事業）＝特別会計の一般会計繰入金', kuri_ippan, sum(t['from_ippan']['amount'] for t in TK))
check(G4, '介護保険特別会計の一般会計繰出金＝一般会計の特別会計繰入金', sum(t['to_ippan']['amount'] for t in TK),
      next(r['amount'] for r in D['rev_kou'] if r['kou'] == '特別会計繰入金'))

G3 = '近隣の区と比べる（総務省 市町村別決算状況調）'
cmp_p = ROOT / 'data' / 'compare.json'
if cmp_p.exists():
    C = json.load(open(cmp_p, encoding='utf-8'))
    check(G3, '23区がすべてそろっている', len(C['ku23']), 23, '{}区', ref='')
    n = sum(1 for c in C['names'] for y in C['years']
            if C['series'][c][y]['kikin_total'] == C['series'][c][y]['kikin_zaicho'] + C['series'][c][y]['kikin_gensai'] + C['series'][c][y]['kikin_tokutei'])
    check(G3, '基金の残高＝財政調整基金＋減債基金＋その他特定目的基金（6区×5年度）', n, len(C['names']) * len(C['years']), '{}件', ref='')
    n = sum(1 for c in C['names'] for y in C['years']
            if abs(C['series'][c][y]['saishutsu_pc'] - C['series'][c][y]['saishutsu'] * 1000 / C['series'][c][y]['pop']) <= 0.5)
    check(G3, '1人あたり歳出＝歳出総額÷人口（6区×5年度）', n, len(C['names']) * len(C['years']), '{}件', ref='')

# 項の決め方の内訳（build_data.py と同じ基準で数え直す）
src = json.load(open(ROOT / 'tools' / 'src' / 'meisai.json', encoding='utf-8'))
exact = {(j['kan'], j['name'], j['amount']) for j in src['jigyo']}
n_exact = sum(1 for p in P if (p['kan'], p['name'], p['amount']) in exact)
out = {'checks': checks, 'info': {'projects': len(P), 'exact': n_exact,
                                  'text': None, 'remainder': None}}
how = json.load(open(ROOT / 'data' / 'kou_basis.json', encoding='utf-8')) if (ROOT / 'data' / 'kou_basis.json').exists() else None
if how:
    out['info'].update(exact=how.get('exact', n_exact), text=how.get('text+amount', 0) + how.get('text', 0), remainder=how.get('remainder', 0))

json.dump(out, open(ROOT / 'data' / 'checks.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for c in checks:
    print('OK ' if c['ok'] else 'NG ', c['label'], c['detail'])
embed.main(out)
if not all(c['ok'] for c in checks):
    sys.exit(1)
