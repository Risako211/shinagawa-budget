# tools/src/ の抽出結果（extract_meisai.py・extract_shisaku.py）から、ページで使う data/*.json と data/*.csv を作る
# 使い方: python3 tools/build_data.py
# 単位はすべて千円
import csv
import json
import pathlib
import re
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'tools' / 'src'
OUT = ROOT / 'data'
OUT.mkdir(exist_ok=True)

M = json.load(open(SRC / 'meisai.json', encoding='utf-8'))
S = json.load(open(SRC / 'shisaku.json', encoding='utf-8'))

TOTAL, TOTAL_PREV = 236914000, 234763000   # 予算書 第1条・総括の合計

# ---- 歳入（款）：総括の本年度・前年度。図の左の列のまとまり（group）を付ける
GROUP_REV = {
    '特別区税': '特別区税', '特別区交付金': '特別区交付金', '地方消費税交付金': '地方消費税交付金',
    '国庫支出金': '国庫支出金', '都支出金': '都支出金', '特別区債': '特別区債', '繰入金': '基金の取り崩しなど',
}
JOYO = {'地方譲与税', '利子割交付金', '配当割交付金', '株式等譲渡所得割交付金', '環境性能割交付金', '地方特例交付金', '交通安全対策特別交付金'}
rev_kan = []
for r in M['rev_kan']:
    g = GROUP_REV.get(r['kan']) or ('譲与税・各種交付金' if r['kan'] in JOYO else 'その他の収入')
    rev_kan.append({'no': r['no'], 'kan': r['kan'], 'amount': r['amount'], 'prev': r['prev'], 'group': g})
assert sum(r['amount'] for r in rev_kan) == TOTAL and sum(r['prev'] for r in rev_kan) == TOTAL_PREV

# ---- 歳入（項）
rev_kou = [{'kan': r['kan'], 'kou': r['kou'], 'amount': r['amount']} for r in sorted(M['rev_kou'], key=lambda r: (r['kan_no'], r['kou_no']))]

# ---- 基金繰入金の内訳（17款1項）と特別会計繰入金（17款2項）
rev_kikin = [{'fund': r['fund'], 'amount': r['amount'], 'prev': r['prev']} for r in M['rev_kikin']]
tokkai = next(r for r in M['rev_kou'] if r['kou'] == '特別会計繰入金')
rev_kikin.append({'fund': '特別会計からの繰入金（介護保険）', 'amount': tokkai['amount'], 'prev': 104710})

# ---- 歳出（款）：総括の本年度・前年度と財源内訳
# 総括の財源内訳は「国都支出金・特別区債・その他・一般財源」。令和8年度は特別区債がどの款も0（空欄）なので、
# 数字が3つなら 国都支出金・その他・一般財源、2つなら その他・一般財源、1つなら 一般財源。
exp_kan = []
for r in M['exp_kan']:
    v = r['_rest']
    kk, so, ip = (v[0], v[1], v[2]) if len(v) == 3 else (0, v[0], v[1]) if len(v) == 2 else (0, 0, v[0])
    assert kk + so + ip == r['amount'], r
    exp_kan.append({'no': r['no'], 'kan': r['kan'], 'amount': r['amount'], 'prev': r['prev'],
                    'kenkoku': kk, 'chihousai': 0, 'sonota': so, 'ippan': ip, 'group': r['kan']})
assert sum(r['amount'] for r in exp_kan) == TOTAL
assert sum(r['kenkoku'] for r in exp_kan) == 64645429 and sum(r['sonota'] for r in exp_kan) == 25613684 and sum(r['ippan'] for r in exp_kan) == 146654887

# ---- 歳出（項）
exp_kou = [{'kan': r['kan'], 'kou': r['kou'], 'amount': r['amount']} for r in sorted(M['exp_kou'], key=lambda r: (r['kan_no'], r['kou_no']))]

# ---- 事業（「款別予算等の主な施策」の小事業）。項・担当課・予算書の頁は、事項別明細書の説明欄と名前・金額で突き合わせる
J = defaultdict(list)
for j in M['jigyo']:
    J[(j['kan'], j['name'])].append(j)
T = defaultdict(list)
for t in M['texts']:
    T[t['kan']].append(t)


def locate(kan, name, amount):
    c = [j for j in J.get((kan, name), []) if j['amount'] == amount]
    if len(c) == 1:
        return c[0], 'exact'
    amt = f'{amount:,}'
    base = re.sub(r'（.+?）$', '', name)
    for key in (name, base):
        hits = [t for t in T[kan] if key in t['text'] and amt in t['text']]
        if hits:
            h = hits[0]
            return {'kou': h['kou'], 'ka': h['ka'], 'pdf_page': h['pdf_page']}, 'text+amount'
    for key in (name, base):
        hits = [t for t in T[kan] if key in t['text']]
        if len({h['kou'] for h in hits}) == 1:
            h = hits[0]
            return {'kou': h['kou'], 'ka': h['ka'], 'pdf_page': h['pdf_page']}, 'text'
    return None, 'none'


projects, how = [], defaultdict(int)
for k in S:
    for it in k['items']:
        loc, h = locate(k['kan'], it['name'], it['amount'])
        how[h] += 1
        projects.append({
            'kan': k['kan'], 'kou': loc['kou'] if loc else None, 'no': it['no'], 'name': it['name'],
            'desc': it['desc'], 'amount': it['amount'], 'new': it['new'], 'up': it['up'],
            'ka': (loc or {}).get('ka'), 'page': (loc or {}).get('pdf_page'), 'shisaku_page': it['page'],
        })
# 突き合わせで項が決まらなかった事業は、款の中で「項の金額 − 決まった事業の合計」の残りにぴったり収まる項に入れる
from itertools import product
for kan in {p['kan'] for p in projects if not p['kou']}:
    un = [p for p in projects if p['kan'] == kan and not p['kou']]
    have = defaultdict(int)
    for p in projects:
        if p['kan'] == kan and p['kou']:
            have[p['kou']] += p['amount']
    short = {r['kou']: r['amount'] - have[r['kou']] for r in M['exp_kou'] if r['kan'] == kan and r['amount'] != have[r['kou']]}
    sols = []
    for combo in product(list(short), repeat=len(un)):
        got = defaultdict(int)
        for p, k in zip(un, combo):
            got[k] += p['amount']
        if all(got[k] == v for k, v in short.items()):
            sols.append(combo)
    assert len(sols) == 1, (kan, [p['name'] for p in un], short, len(sols))
    for p, k in zip(un, sols[0]):
        p['kou'] = k
        how['none'] -= 1
        how['remainder'] += 1
projects.sort(key=lambda p: -p['amount'])
for i, p in enumerate(projects):
    p['id'] = f'P{i + 1:03d}'
assert sum(p['amount'] for p in projects) == TOTAL

# ---- 人口（品川区住民基本台帳による世帯と人口、令和8年4月1日現在）
population = [{'date': '2026-04-01', 'population': 417833, 'basis': '住民基本台帳（品川区「住民基本台帳による世帯と人口」）'}]

# ---- 特別会計（各会計の総括の款別、本年度・前年度）と、一般会計とのお金のやりとり
TK_SHORT = {'国民健康保険事業会計': '国民健康保険', '後期高齢者医療特別会計': '後期高齢者医療',
            '介護保険特別会計': '介護保険', '災害復旧特別会計': '災害復旧'}
kuridashi = {r['to']: r['amount'] for r in M['ippan_kuridashi']}   # 一般会計の歳出側にある繰出金
tokkai = []
for a in M['tokkai']:
    kuri = next((r for r in a['rev'] if r['kan'] == '繰入金'), None)
    kikin_t = [t for t in a['trans'] if t['kind'] == '基金繰入金']
    if a['name'] in kuridashi:
        # 一般会計からの繰入金＝繰入金の款から基金繰入金を引いた額（国保・後期は繰入金の全額）
        fi = {'amount': kuri['amount'] - sum(t['amount'] for t in kikin_t), 'prev': kuri['prev'] - sum(t['prev'] for t in kikin_t)}
        assert fi['amount'] == kuridashi[a['name']], (a['name'], fi, kuridashi[a['name']])
    else:
        fi = {'amount': 0, 'prev': 0}
    to_ip = next(({'amount': t['amount'], 'prev': t['prev']} for t in a['trans'] if t['kind'] == '繰出（一般会計へ）'), {'amount': 0, 'prev': 0})
    assert sum(r['amount'] for r in a['rev']) == a['total'] == sum(r['amount'] for r in a['exp'])
    tokkai.append({
        'name': a['name'], 'short': TK_SHORT[a['name']], 'total': a['total'],
        'prev': sum(r['prev'] for r in a['rev']), 'pdf_page': a['pdf_page'],
        'rev': [{'kan': r['kan'], 'amount': r['amount'], 'prev': r['prev']} for r in a['rev']],
        'exp': [{'kan': r['kan'], 'amount': r['amount'], 'prev': r['prev']} for r in a['exp']],
        'from_ippan': fi, 'to_ippan': to_ip,
        'kikin': [{'name': t['name'], 'amount': t['amount'], 'prev': t['prev']} for t in kikin_t],
    })
# 一般会計の歳入にある「特別会計繰入金」＝介護保険特別会計の一般会計繰出金
assert next(r['amount'] for r in M['rev_kou'] if r['kou'] == '特別会計繰入金') == sum(t['to_ippan']['amount'] for t in tokkai)

DATA = {'rev_kan': rev_kan, 'rev_kou': rev_kou, 'rev_kikin': rev_kikin, 'exp_kan': exp_kan, 'exp_kou': exp_kou,
        'projects': projects, 'population': population}
json.dump(tokkai, open(OUT / 'tokkai.json', 'w', encoding='utf-8'), ensure_ascii=False)
with open(OUT / 'tokkai.csv', 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['会計', '区分', '款', '本年度予算額', '前年度予算額'])
    for t in tokkai:
        for side, rows in (('歳入', t['rev']), ('歳出', t['exp'])):
            for r in rows:
                w.writerow([t['name'], side, r['kan'], r['amount'], r['prev']])
print('tokkai', len(tokkai))
for name, rows in DATA.items():
    json.dump(rows, open(OUT / f'{name}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    with open(OUT / f'{name}.csv', 'w', encoding='utf-8-sig', newline='') as f:
        cols = list(rows[0].keys())
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))
print('事業の項の決め方:', dict(how))
json.dump(dict(how), open(OUT / 'kou_basis.json', 'w', encoding='utf-8'), ensure_ascii=False)
# 項ごとに、事業の合計と事項別明細書の項の金額を比べる（突き合わせの確からしさの目安）
dk = defaultdict(int)
for p in projects:
    dk[(p['kan'], p['kou'])] += p['amount']
diff = [(r['kan'], r['kou'], r['amount'], dk[(r['kan'], r['kou'])]) for r in exp_kou if dk[(r['kan'], r['kou'])] != r['amount']]
print('項の合計が合わない:', len(diff))
for d in diff:
    print('  ', d)
print('項が決まらない事業:', [(p['kan'], p['name']) for p in projects if not p['kou']])
