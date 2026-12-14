# 「各会計予算・事項別明細書」PDFから、一般会計の款・項・財源内訳・基金繰入金・小事業の所属（項・目・担当課・頁）を抜き出すスクリプト
# 使い方: PDF を tools/src/2026tousyoyosan_3.pdf に置き、python3 tools/extract_meisai.py
#   → tools/src/meisai.json
# 必要: poppler-utils の pdftotext（-layout で文字の並びを保ったまま書き出す）
# PDF の出典: 品川区「令和8年度当初予算」
#   https://www.city.shinagawa.tokyo.jp/kusei/zaisei/1005653/1005654.html
import json
import pathlib
import re
import subprocess
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / 'src' / '2026tousyoyosan_3.pdf'
TXT = HERE / 'src' / 'meisai.txt'
OUT = HERE / 'src' / 'meisai.json'

# 一般会計の範囲（PDF の頁、1始まり）。目次（PDF 24頁）で確認
P_SOUKATSU_REV = 26    # 事項別明細書 総括（歳入）
P_REV = (27, 91)       # 歳入 事項別明細
P_SOUKATSU_EXP = 92    # 総括（歳出）財源内訳つき
P_EXP = (93, 227)      # 歳出 事項別明細


def z2h(s):
    return unicodedata.normalize('NFKC', s)


def n(s):
    s = s.replace(',', '').replace('△', '-')
    return int(s)


def pages():
    if not TXT.exists():
        subprocess.run(['pdftotext', '-layout', str(SRC), str(TXT)], check=True)
    return TXT.read_text(encoding='utf-8').split('\f')


def soukatsu_rev(pg):
    rows = []
    for line in pg.split('\n'):
        m = re.match(r'^\s*(\d+)?\s*(\S+?)\s+([\d,]+)\s+([\d,]+)\s+(△?[\d,]+)\s*$', line)
        if m and not re.fullmatch(r'[歳入出合計]+', m.group(2)):  # 「歳入合計」の行は除く（「広域連合支出金」は残す）
            no, name, a, p, d = m.groups()
            rows.append({'no': int(no) if no else 99, 'kan': name, 'amount': n(a), 'prev': n(p), 'diff': n(d)})
    return rows


def soukatsu_exp(pg):
    rows = []
    for line in pg.split('\n'):
        m = re.match(r'^\s*(\d+)\s+(\S+?)\s+([\d,]+)\s+([\d,]+)\s+(△?[\d,]+)\s+(.*)$', line)
        if not m:
            continue
        no, name, a, p, d, rest = m.groups()
        nums = [n(x) for x in re.findall(r'[\d,]+', rest)]
        rows.append({'no': int(no), 'kan': name, 'amount': n(a), 'prev': n(p), 'diff': n(d), '_rest': nums})
    # 財源内訳：国都支出金・特別区債・その他・一般財源。空欄があるので、一般財源（最後）とその他を桁の位置で決める
    return rows


def headers_and_jigyo(pgs, rng, side):
    kan = kou = None
    cur_ka = None
    kous = {}
    jigyo = []
    texts = []
    for pno in range(rng[0], rng[1] + 1):
        lines = pgs[pno - 1].split('\n')
        for i, line in enumerate(lines):
            zl = z2h(line)
            m = re.match(r'^\s*(\d+)款\s*(\S+)\s+([\d,]+)千円', zl)
            if m:
                kan = {'no': int(m.group(1)), 'name': m.group(2), 'amount': n(m.group(3))}
                continue
            m = re.match(r'^\s*(\d+)項\s*(\S+)\s+([\d,]+)千円', zl)
            if m:
                kou = {'no': int(m.group(1)), 'name': m.group(2), 'amount': n(m.group(3))}
                kous[(kan['no'], kou['no'])] = {'kan_no': kan['no'], 'kan': kan['name'], 'kou_no': kou['no'], 'kou': kou['name'], 'amount': kou['amount']}
                continue
            if side != 'exp':
                continue
            if line.strip() and kou:
                texts.append({'kan': kan['name'], 'kou': kou['name'], 'pdf_page': pno, 'text': re.sub(r'\s+', ' ', line.strip()), 'ka': cur_ka})
            # 説明欄の事業：「事業名【担当課】 （人数） 金額」または、その下に字下げして並ぶ「事業名 金額」
            m = re.search(r'(\S+?)(?:【([^】]+)】)?(?:\s+(\d+)人)?(?:\s+([\d,]+))?\s*$', line)
            if m and (m.group(2) or m.group(4)):
                name, ka, _, amt = m.groups()
                if ka:
                    cur_ka = ka
                if amt is None:
                    # 金額が次の行に落ちている
                    for nxt in lines[i + 1:i + 3]:
                        mm = re.match(r'^\s+([\d,]+)\s*$', nxt)
                        if mm:
                            amt = mm.group(1)
                            break
                if amt is None or re.fullmatch(r'[\d,]+', name):
                    continue
                jigyo.append({'kan': kan['name'], 'kou': kou['name'], 'name': name, 'ka': ka or cur_ka,
                              'header': bool(ka), 'amount': n(amt), 'pdf_page': pno})
    return list(kous.values()), jigyo, texts


def kikin(pgs):
    """17款 繰入金 1項 基金繰入金 の目ごとの本年度・前年度"""
    out = []
    on = False
    for pno in range(P_REV[0], P_REV[1] + 1):
        for line in pgs[pno - 1].split('\n'):
            zl = z2h(line)
            if re.match(r'^\s*1項\s*基金繰入金', zl):
                on = True
                continue
            if on and re.match(r'^\s*\d+項', zl):
                on = False
            if not on:
                continue
            m = re.match(r'^\s*(\d+)?\s*(\S+基金繰入金)\s+([\d,]+)\s+([\d,]+)\s+(△?[\d,]+)', line)
            if m:
                no, name, a, p, d = m.groups()
                out.append({'fund': name.replace('繰入金', ''), 'amount': n(a), 'prev': n(p), 'pdf_page': pno})
    # 同じ目が次の頁の見出しの後に重複して出ることはないが、念のため名前で一意にする
    seen, uniq = set(), []
    for r in out:
        if r['fund'] not in seen:
            seen.add(r['fund']); uniq.append(r)
    return uniq


# 特別会計：予算説明書の表紙（「品川区○○会計予算説明書」）の頁から次の会計の表紙の手前までを、その会計の範囲とする
TOKKAI = ['国民健康保険事業会計', '後期高齢者医療特別会計', '介護保険特別会計', '災害復旧特別会計']


def tokkai(pgs):
    starts = []
    for i, pg in enumerate(pgs):
        if i + 1 <= P_EXP[1]:
            continue  # 一般会計より前の目次（PDF 22頁）などは飛ばす
        for name in TOKKAI:
            if re.search(r'品川区' + name + r'予算説明書', re.sub(r'\s+', '', pg[:2500])):
                starts.append((i + 1, name))
    starts.sort()
    out = []
    for k, (p0, name) in enumerate(starts):
        p1 = starts[k + 1][0] - 1 if k + 1 < len(starts) else len(pgs)
        rev = exp = None
        trans = []
        for pno in range(p0, p1 + 1):
            pg = pgs[pno - 1]
            head = re.sub(r'\s+', '', pg[:2500])
            if '総括' in head and '（歳入）' in head and rev is None:
                rev = soukatsu_rev(pg)
            elif '総括' in head and '（歳出）' in head and exp is None:
                exp = [{k_: v for k_, v in r.items() if k_ != '_rest'} for r in soukatsu_exp(pg)]
            for line in pg.split('\n'):
                m = re.match(r'^\s*\d+\s+(一般会計繰入金|一般会計繰|\S*基金繰入金)\s+([\d,]+)\s+([\d,]+)\s+(△?[\d,]+)', line)
                if m:
                    trans.append({'kind': '繰入（一般会計から）' if m.group(1).startswith('一般会計繰入') else ('繰出（一般会計へ）' if m.group(1) == '一般会計繰' else '基金繰入金'),
                                  'name': m.group(1), 'amount': n(m.group(2)), 'prev': n(m.group(3)), 'pdf_page': pno})
        # 第1条の総額（予算本文。説明書より前の頁にある）
        total = None
        for pg in pgs[:60]:
            flat = re.sub(r'\s+', '', pg)
            if '品川区' + name + '予算' in flat:
                m = re.search(r'第１条歳入歳出予算の総額は、歳入歳出それぞれ([\d,]+)千円', flat)
                if m:
                    total = n(m.group(1))
                    break
        out.append({'name': name, 'pdf_page': p0, 'total': total, 'rev': [r for r in rev if r['no'] != 99], 'exp': exp, 'trans': trans})
    return out


def ippan_kuridashi(pgs):
    """一般会計の歳出の説明欄にある、特別会計への繰出金"""
    out = []
    for pno in range(P_EXP[0], P_EXP[1] + 1):
        for line in pgs[pno - 1].split('\n'):
            for m in re.finditer(r'(国民健康保険事業会計|後期高齢者医療特別会計|介護保険特別会計)繰出金(?:【[^】]+】)?\s+([\d,]+)', line):
                out.append({'to': m.group(1), 'amount': n(m.group(2)), 'pdf_page': pno})
    return out


def main():
    pgs = pages()
    rev_kan = soukatsu_rev(pgs[P_SOUKATSU_REV - 1])
    exp_kan = soukatsu_exp(pgs[P_SOUKATSU_EXP - 1])
    rev_kou, _, _ = headers_and_jigyo(pgs, P_REV, 'rev')
    exp_kou, jigyo, texts = headers_and_jigyo(pgs, P_EXP, 'exp')
    out = {'rev_kan': rev_kan, 'exp_kan': exp_kan, 'rev_kou': rev_kou, 'exp_kou': exp_kou,
           'rev_kikin': kikin(pgs), 'jigyo': jigyo, 'texts': texts,
           'tokkai': tokkai(pgs), 'ippan_kuridashi': ippan_kuridashi(pgs)}
    json.dump(out, open(OUT, 'w'), ensure_ascii=False, indent=1)
    for k, v in out.items():
        print(k, len(v))


if __name__ == '__main__':
    main()
