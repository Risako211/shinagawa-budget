# 「款別予算等の主な施策」PDFから、小事業（番号つきの行）を抜き出すスクリプト
# 使い方: PDF を tools/src/2026tousyoyosan_1.pdf に置き、python3 tools/extract_shisaku.py
#   → tools/src/shisaku.json（款・番号・事業名・主な事業内容・金額・頁・新規/レベルアップ）
# 必要: pip install pdfplumber
# PDF の出典: 品川区「令和8年度当初予算」
#   https://www.city.shinagawa.tokyo.jp/kusei/zaisei/1005653/1005654.html
import json
import pathlib
import re

import pdfplumber

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / 'src' / '2026tousyoyosan_1.pdf'
OUT = HERE / 'src' / 'shisaku.json'

# 列の境目（PDF の座標、ポイント）
X_NO = 52      # これより左：通し番号
X_DESC = 270   # これより左：事業名、右：主な事業内容
X_AMT = 720    # これより右：金額


def num(s):
    s = s.replace(',', '').replace('△', '-')
    return int(s) if re.fullmatch(r'-?\d+', s) else None


def lines_of(page, tol=3):
    """単語を y 座標でまとめて行にする（tol ポイント以内は同じ行）。"""
    ws = sorted(page.extract_words(), key=lambda w: (w['top'], w['x0']))
    out = []
    for w in ws:
        if out and abs(w['top'] - out[-1][0]) <= tol:
            out[-1][1].append(w)
        else:
            out.append([w['top'], [w]])
    return [sorted(ws_, key=lambda w: w['x0']) for _, ws_ in out]


def main():
    pdf = pdfplumber.open(SRC)
    kan_list = []  # [{kan, total, items: [...]}]
    cur = None
    pending_kan = None
    done = False
    for pno, page in enumerate(pdf.pages, start=1):
        if done:
            break
        for ws in lines_of(page):
            text = ''.join(w['text'] for w in ws)
            if text.startswith('◇') or text in ('8年度', '主な事業内容') or text.startswith('区分主な事業内容'):
                continue
            left = [w for w in ws if w['x1'] < X_DESC]
            # 特別会計の見出しが出たら終わり（一般会計だけを使う）
            if left and not any(w['x0'] < X_NO and re.fullmatch(r'\d+', w['text']) for w in left) and '会計' in ''.join(w['text'] for w in left):
                done = True
                break
            # 款の見出し：一文字ずつ離して書かれている（例：「議 会 費」）
            if left and all(len(w['text']) == 1 for w in left) and not any(w['x0'] < X_NO for w in left) and len(left) >= 2:
                name = ''.join(w['text'] for w in left)
                if name.endswith('費') or name.endswith('金'):
                    pending_kan = name
                    rest = [w for w in ws if w['x1'] > X_AMT]
                    if rest:
                        cur = {'kan': pending_kan, 'total': num(rest[-1]['text']), 'items': []}
                        kan_list.append(cur); pending_kan = None
                    continue
            amt_w = [w for w in ws if w['x1'] > X_AMT and num(w['text']) is not None]
            no_w = [w for w in ws if w['x0'] < X_NO and re.fullmatch(r'\d+', w['text'])]
            # 款の合計だけの行
            if pending_kan and amt_w and not no_w and len(ws) == 1:
                cur = {'kan': pending_kan, 'total': num(amt_w[0]['text']), 'items': []}
                kan_list.append(cur); pending_kan = None
                continue
            name_w = [w for w in ws if X_NO - 12 <= w['x0'] and w['x1'] <= X_DESC + 2 and w not in no_w]
            desc_w = [w for w in ws if w['x0'] >= X_DESC - 2 and w not in amt_w]
            if no_w:
                item = {
                    'no': int(no_w[0]['text']),
                    'name': ''.join(w['text'] for w in name_w),
                    'desc': ''.join(w['text'] for w in desc_w),
                    'amount': num(amt_w[-1]['text']) if amt_w else None,
                    'page': pno,
                }
                cur['items'].append(item)
            elif cur and cur['items'] and (desc_w or name_w) and not amt_w:
                it = cur['items'][-1]
                if desc_w:
                    it['desc'] += ''.join(w['text'] for w in desc_w)
                if name_w:
                    it['name'] += ''.join(w['text'] for w in name_w)
            elif cur and cur['items'] and amt_w and not no_w and cur['items'][-1]['amount'] is None:
                # 金額だけが次の行に落ちた場合
                cur['items'][-1]['amount'] = num(amt_w[-1]['text'])
                if desc_w:
                    cur['items'][-1]['desc'] += ''.join(w['text'] for w in desc_w)
            elif text.strip():
                print('SKIP p%d: %s' % (pno, text[:80]))
    # ページをまたいだ「（つづき）」の行は、前の事業につなげる
    for k in kan_list:
        merged = []
        for it in k['items']:
            if merged and it['name'].endswith('（つづき）') and it['no'] == merged[-1]['no']:
                merged[-1]['desc'] += it['desc']
                if it['amount'] is not None and merged[-1]['amount'] is None:
                    merged[-1]['amount'] = it['amount']
                continue
            merged.append(it)
        k['items'] = merged
    for k in kan_list:
        for it in k['items']:
            d = it['desc']
            # 行の折り返しでつながった ◎・○ の前に読点を補う（例：「…支援◎賃貸物件…」→「…支援、◎賃貸物件…」）
            d = re.sub(r'([^、，,（(\s])([◎○])', r'\1、\2', d)
            it['desc'] = '' if d in ('－', '-', '―') else d
            it['new'] = '◎' in d
            it['up'] = '○' in d
    json.dump(kan_list, open(OUT, 'w'), ensure_ascii=False, indent=1)
    for k in kan_list:
        s = sum(it['amount'] or 0 for it in k['items'])
        nos = [it['no'] for it in k['items']]
        gaps = [n for a, n in zip(nos, nos[1:]) if n != a + 1]
        print(f"{k['kan']}: 合計 {k['total']:,} / 事業の合計 {s:,} {'一致' if s == k['total'] else '不一致'}"
              f" 件数 {len(nos)} 番号の飛び {gaps[:5]}")


if __name__ == '__main__':
    main()
