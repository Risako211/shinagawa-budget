"""近隣の区・23区との比較データ（data/compare.json）を作り、index.html に埋め込む。

元データはすべて総務省の公開xlsx。初回はダウンロードして tools/.cache/ に置く。
    python3 tools/build_compare.py
小諸版（まるっと予算ナビ@小諸）の tools/build_compare.py をもとに、特別区向けに直したもの。
"""
import json
import pathlib
import re
import statistics
import urllib.request

import openpyxl

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / 'tools' / '.cache'
BASE = 'https://www.soumu.go.jp/main_content/'

# 市町村別決算状況調：年度ごとの「都市」の5表（概況・歳入・目的別・性質別・地方債現在高等）。特別区は都市の表に入っている
KESSAN = {
    'R2': ['000800819', '000800820', '000800822', '000800823', '000800825'],
    'R3': ['000871018', '000871019', '000871020', '000871021', '000871022'],
    'R4': ['000937287', '000937288', '000937289', '000937290', '000937291'],
    'R5': ['000999900', '000999901', '000999902', '000999903', '000999904'],
    'R6': ['001061669', '001061670', '001061671', '001061672', '001061673'],
}
AGE = '001023715'  # 令和7年 住民基本台帳年齢階級別人口（市区町村別・総計）

SHINAGAWA = '131091'
# 品川区勢要覧の「隣接」：北は港区・渋谷区、西は目黒区、南は大田区、臨海部の東は江東区
KINRIN = {'131032': '港区', '131130': '渋谷区', '131105': '目黒区', '131113': '大田区', '131083': '江東区'}


def fetch(fid):
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f'{fid}.xlsx'
    if not p.exists():
        req = urllib.request.Request(BASE + f'{fid}.xlsx', headers={'User-Agent': 'Mozilla/5.0'})
        p.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return p


def load_table(fid):
    """決算状況調の1表を {団体コード: {見出し: 値}} にする。見出しは複数行を '/' でつなぐ。"""
    out = {}
    for ws in openpyxl.load_workbook(fetch(fid), read_only=True, data_only=True):
        rows = list(ws.iter_rows(values_only=True))
        h = next(i for i, r in enumerate(rows) if r and '団体名' in [str(c).strip() if c else '' for c in r])
        ncol = max(len(r) for r in rows)
        hdr = []
        for j in range(ncol):
            parts = [str(rows[i][j]).replace('\n', '').replace('　', '') for i in range(h, h + 6)
                     if j < len(rows[i]) and rows[i][j] not in (None, '')]
            hdr.append('/'.join(parts))
        for r in rows[h + 6:]:
            if r and len(r) > 14 and r[14] and re.fullmatch(r'\d{6}', str(r[14])):
                out.setdefault(str(r[14]), {}).update({hdr[j]: r[j] for j in range(15, len(r)) if r[j] is not None})
    return out


def pick(d, pat):
    for k, v in d.items():
        if re.search(pat, k):
            return v
    return None


def num(x):
    if isinstance(x, (int, float)):
        return x
    return 0 if x in ('-', '－') else None


def indicators(t):
    """1団体1年度の5表から、ページに出す指標を計算する。金額は千円、1人あたりは円。
    特別区は、総務省の表で財政力指数・標準財政規模・将来負担比率が「-」（都と区の合算で計算するため）なので使わない。"""
    g, rv, mk, se, sa = t
    pop = pick(g, r'^住民基本台帳登載人口')

    def pc(x):
        x = num(x)
        return None if x is None else round(x * 1000 / pop)

    return {
        'pop': pop,
        'keijo': num(pick(g, r'^経常収支比率')),
        'jisshitsu_kosai': num(pick(g, r'実質公債費比率')),
        'kikin_pc': pc(pick(sa, r'^積立金現在高$')),
        'zaicho_pc': pc(pick(sa, r'財政調整基金')),
        'chihosai_pc': pc(pick(sa, r'^地方債現在高')),
        'saishutsu_pc': pc(pick(g, r'^歳出総額')),
        'chihozei_pc': pc(pick(rv, r'^一/地方税$')),
        'kofukin_pc': pc(pick(rv, r'特別区財政調整交付金')),
        'furusato_pc': pc(pick(rv, r'ふるさと納税')),
        'minsei_pc': pc(pick(mk, r'^三/民生費')),
        'kyoiku_pc': pc(pick(mk, r'^十/教育費')),
        'kensetsu_pc': pc(pick(se, r'^六/普通建設事業費')),
        'shokuin_pk': round(num(pick(se, r'職員総数')) / pop * 1000, 2),
        # 以下は千円のまま（23区の平均・順位は取らない）
        'kikin_total': num(pick(sa, r'^積立金現在高$')),
        'kikin_zaicho': num(pick(sa, r'財政調整基金')),
        'kikin_gensai': num(pick(sa, r'^減債基金')),
        'kikin_tokutei': num(pick(sa, r'その他特定目的基金')),
        'chihosai': num(pick(sa, r'^地方債現在高')),
        'saishutsu': num(pick(g, r'^歳出総額')),
    }


RAW = ['kikin_total', 'kikin_zaicho', 'kikin_gensai', 'kikin_tokutei', 'chihosai', 'saishutsu']
# 1人あたり（人口千人あたり）の指標：23区の平均は「23区の合計÷23区の人口」（人口で重みづけ）
PER_CAPITA = ['kikin_pc', 'zaicho_pc', 'chihosai_pc', 'saishutsu_pc', 'chihozei_pc', 'kofukin_pc', 'furusato_pc', 'minsei_pc', 'kyoiku_pc', 'kensetsu_pc', 'shokuin_pk']
# 比率の指標：23区の平均は単純平均
RATIO = ['keijo', 'jisshitsu_kosai']


def main():
    targets = {SHINAGAWA: '品川区', **KINRIN}
    # 23区（団体コード 1310xx〜1312xx）。名前は令和6年度の概況の表から取る
    ku = {}
    for ws in openpyxl.load_workbook(fetch(KESSAN['R6'][0]), read_only=True, data_only=True):
        for r in ws.iter_rows(values_only=True):
            if r and len(r) > 15 and r[14] and re.fullmatch(r'131\d{3}', str(r[14])) and r[15] and str(r[15]).strip().endswith('区'):
                ku[str(r[14])] = str(r[15]).strip()
    if len(ku) != 23:
        raise SystemExit(f'23区にならない: {len(ku)}')
    years = list(KESSAN)
    series, avg, rank, ku23 = {c: {} for c in targets}, {}, {}, {}
    profile = {}
    for y, files in KESSAN.items():
        tables = [load_table(f) for f in files]
        per = {c: indicators([tb.get(c, {}) for tb in tables]) for c in ku}
        for c in targets:
            series[c][y] = per[c]
        a = {}
        pop_sum = sum(per[c]['pop'] for c in ku)
        for k in PER_CAPITA:
            vals = [(per[c][k], per[c]['pop']) for c in ku if per[c][k] is not None]
            a[k] = round(sum(v * p for v, p in vals) / sum(p for _, p in vals), 2)
        for k in RATIO:
            vals = [per[c][k] for c in ku if per[c][k] is not None]
            a[k] = round(statistics.mean(vals), 3)  # 表示で小数1桁に丸める。ここで2桁に丸めると二重の丸めになる
        a['pop'] = round(pop_sum / 23)
        avg[y] = a
        # 23区の中での順位（大きいほうから）
        rank[y] = {}
        for k in PER_CAPITA + RATIO:
            vals = [per[c][k] for c in ku if per[c][k] is not None]
            me = per[SHINAGAWA][k]
            rank[y][k] = {'rank': 1 + sum(1 for v in vals if v > me), 'n': len(vals), 'ties': sum(1 for v in vals if v == me)}
        if y == 'R6':
            ku23 = {c: {'name': ku[c], **{k: v for k, v in per[c].items() if k not in RAW}} for c in sorted(ku)}
            for c in targets:
                g = tables[0][c]
                profile[c] = {
                    'area': pick(g, r'^面積'),
                    'ind1': pick(g, r'第１次'), 'ind2': pick(g, r'第２次'), 'ind3': pick(g, r'第３次'),
                }

    # 検算：積立金現在高 = 財政調整基金 + 減債基金 + その他特定目的基金（比べる区・全年度）
    bad = [(c, y) for c in targets for y in years
           if series[c][y]['kikin_total'] != series[c][y]['kikin_zaicho'] + series[c][y]['kikin_gensai'] + series[c][y]['kikin_tokutei']]
    if bad:
        raise SystemExit(f'積立金現在高と内訳の合計が合わない: {bad}')

    # 高齢化率（65歳以上の割合）
    ws = openpyxl.load_workbook(fetch(AGE), read_only=True, data_only=True).active
    for r in ws.iter_rows(values_only=True):
        if r[3] == '計' and str(r[0]) in targets and r[4]:
            profile[str(r[0])]['aging'] = round(sum(r[18:26]) / r[4] * 100, 1)

    out = {
        'years': years,
        'names': targets,
        'self': SHINAGAWA,
        'kinrin': list(KINRIN),
        'series': series,
        'avg': avg,
        'rank': rank,
        'profile': profile,
        'ku23': ku23,
    }
    (ROOT / 'data' / 'compare.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')

    # Excel で開ける CSV（1行＝1団体×1年度、最後に23区の平均）
    keys = list(series[SHINAGAWA]['R6'])
    lines = [','.join(['団体コード', '団体名', '年度'] + keys)]
    for c, name in targets.items():
        for y in years:
            lines.append(','.join([c, name, y] + ['' if series[c][y][k] is None else str(series[c][y][k]) for k in keys]))
    for y in years:
        lines.append(','.join(['', '23区の平均', y] + [str(avg[y].get(k, '')) for k in keys]))
    (ROOT / 'data' / 'compare.csv').write_text('\ufeff' + '\n'.join(lines) + '\n', encoding='utf-8')
    print('data/compare.json を作りました')
    for y in years:
        s_ = series[SHINAGAWA][y]
        print(y, '品川 人口', s_['pop'], '経常', s_['keijo'], '歳出/人', s_['saishutsu_pc'], '区税/人', s_['chihozei_pc'], '| 23区平均 歳出/人', avg[y]['saishutsu_pc'], '経常', avg[y]['keijo'], '| 順位 歳出/人', rank[y]['saishutsu_pc'])


if __name__ == '__main__':
    main()
