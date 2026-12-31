"""構成案の図を SVG で描く。部分の数に合わせて大きさを変える。製品名は書かず、役割の名前を使う。"""
import unicodedata
from html import escape

FONT = "'Noto Sans JP','Hiragino Sans','Yu Gothic UI',Meiryo,sans-serif"
CORE, AUX, RUN, DEP, MNG, GRAY, INK, SUB = "#e8590c", "#e0a800", "#2b8a3e", "#c2255c", "#1971c2", "#868e96", "#1f2328", "#57606a"
KINDS = {"db": "DB", "queue": "キュー", "cache": "キャッシュ", "blob": "ストレージ"}
W, CARD, STEP = 1240, 64, 78


def width(s, size):
    return sum(size if unicodedata.east_asian_width(c) in "FWA" else size * 0.58 for c in s)


def cut(s, size, room):
    if width(s, size) <= room:
        return s
    while s and width(s + "…", size) > room:
        s = s[:-1]
    return s + "…"


def text(x, y, s, size=13, color=INK, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>'


def card(x, y, w, title, sub="", color=GRAY, h=CARD):
    t = y + (27 if sub else h / 2 + 5)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#fff" stroke="{color}" stroke-width="2"/>' + text(x + 14, t, cut(title, 13.5, w - 24), 13.5, INK, 700)
            + (text(x + 14, t + 19, cut(sub, 11.5, w - 24), 11.5, SUB) if sub else ""))


def group(x, y, w, h, label, color, fill="#fff", dash=False):
    tw = width(label, 12.5) + 22
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{color}" stroke-width="1.5"{" stroke-dasharray=" + chr(34) + "6 5" + chr(34) if dash else ""}/>'
            f'<rect x="{x + 14}" y="{y - 11}" width="{tw:g}" height="22" rx="11" fill="{color}"/>' + text(x + 14 + tw / 2, y + 4.5, label, 12.5, "#fff", 700, "middle"))


def arrow(points, color=SUB, label="", at=None):
    d = "M" + " L".join(f"{x},{y}" for x, y in points)
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" marker-end="url(#a{color[1:]})"/>' + (text(*at, label, 12, color, 700, "middle") if label else "")


def draw(p):
    public = [c for c in p.components if c["exposure"] == "public"]
    boxed = [c for c in p.components if c["role"] == "sandbox"]
    inside = [c for c in p.components if c["exposure"] != "public" and c not in boxed]
    uses = [u.split(":") for c in p.components for u in c["uses"]]
    stores = list(dict.fromkeys((u[0], u[1]) for u in uses if u[0] != "external"))
    outside = list(dict.fromkeys(u[1] for u in uses if u[0] == "external"))
    rows = max(len(public), len(inside), len(stores), 2)
    top, body = 172, rows * STEP + 34
    height = top + body + (CARD + 74 if outside or boxed else 30) + 50
    out = [group(24, 34, W - 48, 100, "適用の流れ", DEP, "#fff8fb")]
    steps = [("修正版", "1 時間ごとに取り込む", GRAY), ("再ビルドと検査", "影響は自動のテストで確かめる", DEP), ("レジストリ", "署名したイメージ", DEP), ("配信の制御", "進めるか、戻すか", DEP), ("台帳と照合", "部品と、動いている版", MNG)]
    for i, (a, b, c) in enumerate(steps):
        x = 44 + i * 234
        out.append(card(x, 54, 206, a, b, c))
        if i < 4:
            out.append(arrow([(x + 206, 86), (x + 230, 86)]) if i < 3 else arrow([(x + 206, 86), (x + 230, 86)], MNG))
    mid = top + 18 + STEP * 0.5
    out += [card(24, mid, 112, "利用者"), card(170, mid, 150, "エッジ（WAF）", "静的な案内も置く" if p.features["has_ui"] else "検査、振り分け", RUN), arrow([(136, mid + 32), (166, mid + 32)])]
    out.append(group(350, top, 540, body, "閉じたネットワーク（自社で適用する範囲）", GRAY, "#fbfbfd", True))
    for column, x in ((public, 370), (inside, 634)):
        for i, c in enumerate(column):
            way = {"標準のカナリア": "少しずつ切り替える", "短いカナリア": "少しずつ切り替える", "メンテナンス時間に適用": "メンテナンス時間に適用"}.get(c["normal"], "止めて直す")
            out.append(card(x, top + 22 + i * STEP, 236, c["name"], f"{'コア' if c['tier'] == 'core' else '補助'}、{way}", CORE if c["tier"] == "core" else AUX))
    if public:
        out.append(arrow([(320, mid + 32), (346, mid + 32)]))
    if stores:
        out.append(group(930, top, 286, body, "マネージドサービス" if p.value("data.managed_services") is not False else "データとキュー（自社で運用）", RUN))
        out += [card(950, top + 22 + i * STEP, 246, n, KINDS[k], RUN) for i, (k, n) in enumerate(stores)] + [arrow([(890, top + 54), (926, top + 54)])]
    if boxed:
        y = top + body + 40
        out += [card(350, y, 300, boxed[0]["name"], "補助、外部にも DB にもつながらない", AUX), arrow([(500, top + body), (500, y - 4)], SUB, "ファイルを渡す", (560, y - 14))]
    if outside:
        y = top + body + 40
        out += [card(690, y, 200, "外部通信の制御", "許可した宛先だけ", RUN), card(930, y, 286, "外部サービス", "、".join(outside), GRAY), arrow([(790, top + body), (790, y - 4)]), arrow([(890, y + 32), (926, y + 32)])]
    out.append(arrow([(849, 118), (849, top - 14)], DEP, "版を置き換える、止める", (755, 156)))
    x = 24
    for color, label in ((CORE, "コア（止まると主目的を果たせない）"), (AUX, "補助（止まってもほかは使える）"), (RUN, "事業者が更新する、または守りの仕組み")):
        out += [f'<rect x="{x}" y="{height - 34}" width="22" height="16" rx="4" fill="#fff" stroke="{color}" stroke-width="2.2"/>', text(x + 30, height - 21, label, 12.5, SUB)]
        x += 30 + width(label, 12.5) + 26
    heads = "".join(f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in (SUB, DEP, MNG))
    title = escape(f"{p.a['system']['name']} の構成図")
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height:g}" width="{W}" height="{height:g}" font-family="{FONT}"><title>{title}</title><defs>{heads}</defs><rect width="{W}" height="{height:g}" fill="#fff"/>{"".join(out)}</svg>\n'
