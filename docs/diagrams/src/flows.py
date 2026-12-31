"""説明文書の流れ図を SVG で書き出す。使い方は ../README.md を参照。

製品を決めない図なので、アイコンは特定のクラウドのものを使わない。
"""
import pathlib
import re
import sys
import unicodedata
from html import escape

ICONS = pathlib.Path(sys.argv[1]) / "tabler/icons/outline"
OUT = pathlib.Path(__file__).resolve().parent.parent
FONT = "'Noto Sans JP','Hiragino Sans','Yu Gothic UI',Meiryo,sans-serif"
INK, SUB, LINE = "#1f2328", "#57606a", "#57606a"
OPS, MNG, DEP, RUN, APP = "#5f3dc4", "#1971c2", "#c2255c", "#2b8a3e", "#e8590c"  # レイヤーの色
AUX, GRAY, BAD = "#e0a800", "#868e96", "#c92a2a"
NAMES = {OPS: "オペレーション", MNG: "管理基盤", DEP: "デプロイ基盤", RUN: "実行基盤", APP: "アプリ"}
# 役割ごとのアイコン（Tabler Icons、MIT ライセンス）と色
BLUE, TEAL, VIOLET, SLATE = "#1864ab", "#087f5b", "#5f3dc4", "#343a40"
IC = {
    "user": ("users", SLATE), "browser": ("browser", SLATE), "code": ("code", SLATE), "file": ("file-text", SLATE), "gear": ("settings", SLATE), "clock": ("clock", SLATE),
    "edge": ("world-share", TEAL), "waf": ("shield-half", TEAL), "firewall": ("wall", TEAL), "net": ("network", TEAL), "sandbox": ("shield-lock", TEAL), "split": ("arrows-split-2", TEAL),
    "id": ("id-badge-2", TEAL), "idp": ("user-check", TEAL), "key": ("key", TEAL), "cspm": ("scan", TEAL),
    "app": ("box", BLUE), "worker": ("settings-cog", BLUE), "module": ("puzzle", BLUE), "orch": ("route", BLUE), "build": ("hammer", BLUE), "pipeline": ("git-commit", BLUE), "branch": ("git-branch", BLUE), "commit": ("git-commit", BLUE),
    "queue": ("stack-2", VIOLET), "bus": ("broadcast", VIOLET), "db": ("database", VIOLET), "read": ("database-search", VIOLET), "static": ("folder", VIOLET), "registry": ("archive", VIOLET), "ledger": ("notebook", VIOLET), "sbom": ("list-details", VIOLET),
    "monitor": ("activity", BLUE), "metrics": ("chart-line", BLUE), "bell": ("bell", BLUE), "search": ("search", BLUE), "check": ("checkbox", BLUE), "rule": ("adjustments-horizontal", BLUE), "bug": ("bug", BAD), "error": ("alert-circle", BAD),
}


def width(s, size):
    """文字列の幅の見積もり。全角は 1 字、半角は 0.58 字と数える。"""
    return sum(size if unicodedata.east_asian_width(c) in "FWA" else size * 0.58 for c in s)


class Fig:
    def __init__(self, name, title, w, h):
        self.name, self.title, self.w, self.h = name, title, w, h
        self.back, self.lines, self.front, self.tags, self.n, self.cols = [], [], [], [], {}, {}

    def text(self, x, y, s, size=13, color=INK, weight=400, anchor="middle", halo=False):
        ex = ' paint-order="stroke" stroke="#fff" stroke-width="5" stroke-linejoin="round"' if halo else ""
        return (f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{color}" font-weight="{weight}" '
                f'text-anchor="{anchor}"{ex}>{escape(s)}</text>')

    def icon(self, key, x, y, size):
        if key in ("stop", "undo", "warn"):  # アイコン集に合うものがないので、図形で描く
            g = {"stop": f'<circle cx="18" cy="18" r="16" fill="{BAD}"/><rect x="11" y="11" width="14" height="14" rx="2" fill="#fff"/>',
                 "undo": f'<circle cx="18" cy="18" r="16" fill="{BAD}"/><path d="M12,23 H20 a5,5 0 0 0 0,-10 H11 M15,8.5 L10.5,13 L15,17.5" fill="none" '
                         'stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>',
                 "warn": '<path d="M18,3 L34,32 H2 z" fill="#f59f00" stroke="#f59f00" stroke-width="2" stroke-linejoin="round"/>'
                         '<path d="M18,13 V22 M18,27 V27.5" stroke="#fff" stroke-width="3.4" stroke-linecap="round"/>'}[key]
            return f'<g transform="translate({x:g},{y:g}) scale({size / 36:g})">{g}</g>'
        name, color = IC[key]
        body = re.search(r"<svg[^>]*>(.*)</svg>", (ICONS / f"{name}.svg").read_text(encoding="utf-8"), re.S)[1]
        return (f'<g transform="translate({x:g},{y:g}) scale({size / 24:g})" fill="none" stroke="{color}" stroke-width="1.6" '
                f'stroke-linecap="round" stroke-linejoin="round">{re.sub(r"\s+", " ", body).strip()}</g>')

    def fit(self, s, size, room, where):
        if width(s, size) > room + 1:
            print(f"  はみ出し {self.name}: 「{s}」 {width(s, size):.0f} > {room:.0f}（{where}）")

    def group(self, x, y, w, h, label, color, fill="#fbfbfd", dash="", lx=14):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.back.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{color}" stroke-width="1.5"{d}/>')
        tw = width(label, 12.5) + 22
        self.back.append(f'<rect x="{x + lx}" y="{y - 11}" width="{tw:g}" height="22" rx="11" fill="{color}"/>')
        self.back.append(self.text(x + lx + tw / 2, y + 4.5, label, 12.5, "#fff", 700))

    def card(self, key, x, y, icon, title, sub="", color=GRAY, w=196, h=76, fill="#fff", dash=""):
        """x, y は中心。左にアイコン、右に役割名と説明を置く。"""
        self.n[key] = (x, y, w, h)
        d = f' stroke-dasharray="{dash}"' if dash else ""
        l, t = x - w / 2, y - h / 2
        self.front.append(f'<rect x="{l:g}" y="{t:g}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{color}" stroke-width="2"{d}/>')
        tx = l + 12
        if icon:
            self.front.append(self.icon(icon, l + 11, y - 18, 36)); tx = l + 56
        ts, ss = title.split("\n"), [s for s in sub.split("\n") if s]
        room = l + w - 7 - tx
        yy = y - (len(ts) * 18 + len(ss) * 16) / 2 + 13.5
        for s in ts:
            self.fit(s, 13.5, room, "題"); self.front.append(self.text(tx, yy, s, 13.5, INK, 700, "start")); yy += 18
        for s in ss:
            self.fit(s, 11.5, room, "説明"); self.front.append(self.text(tx, yy - 1, s, 11.5, SUB, 400, "start")); yy += 16

    def ask(self, key, x, y, text, color=GRAY, w=210, h=112):
        """分岐。"""
        self.n[key] = (x, y, w, h)
        self.front.append(f'<path d="M{x - w / 2:g},{y} L{x},{y - h / 2:g} L{x + w / 2:g},{y} L{x},{y + h / 2:g} z" fill="#fffdf5" '
                          f'stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        ls = text.split("\n")
        for i, s in enumerate(ls):
            self.front.append(self.text(x, y + 5 + (i - (len(ls) - 1) / 2) * 18, s, 13, INK, 700))

    def port(self, key, side, off=0):
        x, y, w, h = self.n[key]
        return {"l": (x - w / 2, y + off), "r": (x + w / 2, y + off), "t": (x + off, y - h / 2), "b": (x + off, y + h / 2)}[side]

    def link(self, a, b, label="", via=(), color=LINE, dash=False, at=None, anchor="middle", both=False):
        """a, b は "名前:辺:ずれ"。via は途中の点。at は文字の位置。"""
        p = lambda s: self.port(*(lambda q: (q[0], q[1], float(q[2]) if len(q) > 2 else 0))(s.split(":")))
        (x1, y1), (x2, y2) = p(a), p(b)
        pts = [(x1, y1), *via]
        sa, sb = a.split(":")[1], b.split(":")[1]
        if not via and x1 != x2 and y1 != y2:
            if sa in "lr" and sb in "lr":
                m = (x1 + x2) / 2; pts += [(m, y1), (m, y2)]
            elif sa in "tb" and sb in "tb":
                m = (y1 + y2) / 2; pts += [(x1, m), (x2, m)]
            else:
                pts += [(x2, y1)] if sa in "lr" else [(x1, y2)]
        g = 3
        ex, ey = {"l": (x2 - g, y2), "r": (x2 + g, y2), "t": (x2, y2 - g), "b": (x2, y2 + g)}[sb]
        pts.append((ex, ey))
        self.cols.setdefault(color, f"m{len(self.cols)}")
        mk = self.cols[color]
        self.lines.append('<path d="M' + " L".join(f"{x:g},{y:g}" for x, y in pts) + f'" fill="none" stroke="{color}" stroke-width="2" '
                          f'stroke-linejoin="round"{" stroke-dasharray=" + chr(34) + "7 4" + chr(34) if dash else ""} marker-end="url(#{mk})"'
                          + (f' marker-start="url(#{mk})"' if both else "") + "/>")
        if label:
            if not at:
                seg = max(zip(pts, pts[1:]), key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
                (ax, ay), (bx, by) = seg
                at = ((ax + bx) / 2, ay - 8) if ay == by else (ax + 9, (ay + by) / 2 + 4)
                anchor = "middle" if ay == by else "start"
            for i, s in enumerate(label.split("\n")):
                self.tags.append(self.text(at[0], at[1] + i * 16, s, 12, color if color != LINE else "#343a40", 700, anchor, True))

    def num(self, key, n, dx=0, dy=0):
        """カードの左上に、本文の説明と対応する番号を付ける。"""
        x, y, w, h = self.n[key]
        cx, cy = x - w / 2 + dx, y - h / 2 + dy
        self.tags.append(f'<circle cx="{cx:g}" cy="{cy:g}" r="12.5" fill="{INK}" stroke="#fff" stroke-width="2"/>' + self.text(cx, cy + 4.8, str(n), 13, "#fff", 700))

    def legend(self, items, y=None, x=24):
        y = y or self.h - 30
        for col, lab in items:
            self.front.append(f'<rect x="{x}" y="{y - 12}" width="22" height="16" rx="4" fill="#fff" stroke="{col}" stroke-width="2.2"/>')
            self.front.append(self.text(x + 30, y + 1, lab, 12.5, SUB, 400, "start")); x += 30 + width(lab, 12.5) + 26

    def save(self):
        mk = "".join(f'<marker id="{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
                     f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c, i in self.cols.items())
        (OUT / f"{self.name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" font-family="{FONT}">'
            f'<title>{escape(self.title)}</title><defs>{mk}</defs><rect width="{self.w}" height="{self.h}" fill="#fff"/>'
            + "".join(self.back + self.lines + self.front + self.tags) + "</svg>", encoding="utf-8")


LEG = lambda *c: [(x, NAMES[x]) for x in c]


def operations():
    f = Fig("operations-overview", "オペレーションの全体像", 1280, 746)
    f.group(24, 40, 300, 474, "前もって決める", OPS, "#faf8ff"); f.n["A"] = (174, 277, 300, 474)
    for k, y, ic, a, b in (("d1", 98, "clock", "更新の間隔", "受け入れ条件も決める"), ("d2", 186, "warn", "緊急とみなす条件", "4 つの条件"), ("d3", 274, "rule", "縮退の段階", "L0 から L4"),
                           ("d4", 362, "file", "見送りと除外の期限", "理由を残し、30 日まで"), ("d5", 450, "metrics", "時間の目標", "平常と緊急に分ける")):
        f.card(k, 174, y, ic, a, b, OPS, 264, 74)
    f.group(388, 176, 628, 430, "その場で判断する", OPS, "#faf8ff")
    f.card("mng", 540, 80, "search", "管理基盤", "脆弱性や異常を見つける", MNG, 236)
    f.ask("q", 540, 270, "自動で進めて\nよい場面か", OPS, 220, 116)
    f.card("auto", 872, 270, "gear", "自動で進める", "定期更新、補助の停止、\n緊急パッチ", OPS, 232, 80); f.card("call", 540, 424, "bell", "当番を呼ぶ", "15 分、30 分で\n次の担当へ進む", OPS, 220, 80)
    f.card("man", 872, 424, "user", "人が決める", "コアの停止、\n修正版なしの再開", OPS, 232, 80); f.card("fb", 872, 546, "rule", "事前に決めた動作", "補助は停止を続け、\nコアには L1 を適用", OPS, 232, 80)
    f.card("dep", 1158, 270, "orch", "デプロイ基盤", "置き換える、止める", DEP, 206); f.card("rev", 640, 672, "check", "記録と訓練", "かかった時間を測り、定期的に動かす", OPS, 300, 72)
    f.link("A:r:-7", "q:l", "条件を渡す", at=(376, 258)); f.link("mng:b", "q:t"); f.link("q:r", "auto:l", "はい", color=RUN); f.link("auto:r", "dep:l")
    f.link("q:b", "call:t", "いいえ"); f.link("call:r", "man:l", "応答あり"); f.link("call:b", "fb:l", "30 分応答なし", [(540, 546)], BAD, at=(645, 538))
    f.link("man:r", "dep:b:-20", via=[(1138, 424)]); f.link("fb:r", "dep:b:20", via=[(1178, 546)]); f.link("dep:b:60", "rev:r", "結果", [(1218, 672)], at=(1010, 664)); f.link("rev:l", "A:b", "見直す", [(174, 672)], at=(330, 664))
    f.num("A", 1); f.num("mng", 2); f.num("auto", 3); f.num("call", 4); f.num("fb", 5); f.num("rev", 6)
    f.legend(LEG(OPS, MNG, DEP), 724, 40); f.save()


def management():
    f = Fig("management-overview", "管理基盤の全体像", 1280, 668)
    f.group(300, 40, 588, 562, "管理基盤", MNG, "#f7fbff")
    f.card("src", 134, 116, "bug", "脆弱性の情報", "悪用の一覧を含む", GRAY, 212); f.card("dep", 134, 222, "orch", "デプロイ基盤", "イメージ、部品の一覧、\n切り替えた版", DEP, 212); f.card("run", 134, 440, "app", "実行基盤", "稼働中の版、指標、\n通信の記録", RUN, 212)
    f.card("led", 434, 222, "ledger", "台帳", "部品、版、担当者", MNG, 212); f.card("cs", 434, 334, "cspm", "スキャン", "イメージの部品と脆弱性", MNG, 212)
    f.card("obs", 434, 440, "metrics", "観測", "版ごとの指標、ログ", MNG, 212); f.card("ext", 434, 530 - 4, "browser", "外形監視", "利用者と同じ経路", MNG, 212, 64)
    f.card("imp", 434, 116, "bug", "情報の取り込み", "手元にコピーする", MNG, 212); f.card("mat", 752, 116, "search", "照合", "5 分ごと", MNG, 200); f.card("ntf", 752, 500, "bell", "通知", "知らせる、呼ぶ", MNG, 200)
    f.card("stop", 1132, 90, "stop", "停止・再開の制御", "補助の停止、緊急パッチ", DEP, 236); f.card("edge", 1132, 206, "waf", "エッジの制御", "WAF の強化と解除", DEP, 236)
    f.card("orch", 1132, 340, "orch", "配信オーケスト\nレーター", "進めるか戻すかを判定", DEP, 236, 84); f.card("duty", 1132, 500, "user", "当番", "オペレーション", OPS, 236)
    f.link("src:r", "imp:l"); f.link("imp:r", "mat:l"); f.link("dep:r", "led:l"); f.link("run:r:-14", "led:l:22", "", [(272, 426), (272, 244)]); f.link("run:r", "obs:l"); f.link("run:r:18", "ext:l", "", [(280, 458), (280, 526)])
    f.link("led:r", "mat:b:-50", "", [(702, 222)]); f.link("led:b", "cs:t", "", both=True); f.link("dep:r:20", "cs:l", "", [(258, 242), (258, 334)]); f.link("cs:r", "ntf:t:-50", "食い違い", [(702, 334)], at=(612, 326))
    f.link("mat:r:-26", "stop:l", "停止を指示"); f.link("mat:r:14", "edge:l:-12", "修正版なしの\nコア", [(930, 130), (930, 194)], at=(922, 176), anchor="end")
    f.link("mat:b:20", "ntf:t:20", "知らせる、\n呼ぶ", at=(780, 390), anchor="start"); f.link("obs:r", "orch:l", "指標", [(960, 440), (960, 340)], at=(985, 332)); f.link("obs:r", "edge:l:16", "", [(944, 440), (944, 222)])
    f.tags.append(f.text(938, 290, "攻撃の急増、", 12, "#343a40", 700, "end", True)); f.tags.append(f.text(938, 306, "誤遮断", 12, "#343a40", 700, "end", True))
    f.link("ext:r", "ntf:l:26", ""); f.link("obs:r:30", "ntf:l:-4", "拒否した通信", [(612, 470), (612, 496)], at=(600, 460)); f.link("ext:b:40", "orch:l:22", "新旧の両方に及ぶ悪化", [(474, 584), (978, 584), (978, 362)], at=(700, 577)); f.link("ntf:r", "duty:l")
    f.num("led", 1); f.num("mat", 2); f.num("obs", 3); f.num("ext", 4); f.num("cs", 5); f.num("ntf", 6)
    f.legend(LEG(OPS, MNG, DEP, RUN), 642); f.save()


def deployment():
    f = Fig("deployment-overview", "デプロイ基盤の全体像", 1280, 650)
    f.group(262, 40, 720, 256, "置き換える", DEP, "#fff8fb"); f.group(262, 344, 720, 232, "緊急時に止める、守りを固める", DEP, "#fff8fb", lx=430); f.group(1032, 40, 224, 536, "実行基盤", RUN, "#f6fcf8")
    f.card("fix", 122, 110, "bug", "修正版、機能の変更", "", GRAY, 204, 64); f.card("ops", 122, 232, "clock", "オペレーション", "更新の間隔、受け入れ条件", OPS, 204); f.card("mng", 122, 462, "search", "管理基盤", "停止と WAF の強化を\n指示する", MNG, 204, 80)
    f.card("pipe", 382, 110, "pipeline", "パイプライン", "再ビルド、検査、署名", DEP, 212); f.card("reg", 626, 110, "registry", "コンテナ\nレジストリ", "", DEP, 192); f.card("orch", 866, 110, "orch", "配信オーケスト\nレーター", "", DEP, 200)
    f.card("wd", 610, 232, "monitor", "独立ウォッチ\nドッグ", "", DEP, 160); f.card("ctl", 866, 232, "split", "配信制御", "新旧の配分を変える", DEP, 200)
    f.card("stop", 700, 412, "stop", "停止・再開の制御", "止めて、直して、再開する", DEP, 262); f.card("edge", 700, 516, "waf", "エッジの制御", "用意した設定に切り替える", DEP, 262)
    f.card("ver", 1144, 232, "app", "新旧の版", "", RUN, 186, 70); f.card("bad", 1144, 412, "warn", "脆弱性の\nある版", "", RUN, 186, 70); f.card("waf", 1144, 516, "edge", "エッジ", "WAF", RUN, 186, 70)
    f.link("fix:r", "pipe:l"); f.link("pipe:r", "reg:l"); f.link("reg:r", "orch:l"); f.link("orch:b", "ctl:t"); f.link("wd:r", "ctl:l", "時間切れ", dash=True, at=(727, 224)); f.link("ctl:r", "ver:l", "配分", at=(1008, 224))
    f.link("ops:r", "pipe:b:-40", "", [(342, 232)]); f.link("stop:l", "pipe:b:20", "緊急パッチを始める", [(402, 412)], at=(412, 316), anchor="start")
    f.link("mng:r:-14", "stop:l:20", "", [(300, 448), (300, 432)]); f.link("mng:r:14", "edge:l", "", [(300, 476), (300, 516)]); f.link("stop:r:8", "bad:l:8", "止める", color=BAD, at=(944, 436)); f.link("ops:b", "stop:t:-90", "コアの停止を承認", [(122, 328), (610, 328)], at=(136, 320), anchor="start"); f.link("stop:r:-20", "ver:l:16", "確かめて再開", [(1006, 392), (1006, 248)], RUN, at=(998, 336), anchor="end"); f.link("edge:r", "waf:l", "切り替える", at=(944, 508))
    f.num("pipe", 1); f.num("reg", 2); f.num("orch", 3); f.num("wd", 4); f.num("stop", 5); f.num("edge", 6)
    f.legend(LEG(OPS, MNG, DEP, RUN), 622); f.save()


def pipeline_identities():
    f = Fig("pipeline-identities", "ビルド、署名、本番デプロイ、基盤変更の権限の分離", 1450, 714)
    f.group(24, 30, 1402, 160, "作る権限", DEP, "#fff8fb"); f.group(24, 214, 1402, 130, "署名する権限", DEP, "#fff8fb")
    f.group(24, 368, 1402, 130, "本番へ入れる権限", DEP, "#fff8fb"); f.group(24, 522, 1402, 130, "基盤を変える権限", DEP, "#fff8fb")
    f.card("src", 150, 124, "branch", "保護ブランチ", "パッチ用ブランチ", GRAY); f.card("asm", 402, 124, "app", "組み立てのジョブ", "クラウドの権限なし\n再ビルド、検査、テスト", DEP, 220)
    f.card("build", 660, 124, "pipeline", "build 環境", "OIDC の主体：build\n登録と記録だけを行う", DEP, 214)
    f.card("sign", 660, 282, "key", "sign 環境", "OIDC の主体：sign\n出どころを確かめて署名", DEP, 214)
    f.card("reg", 980, 124, "registry", "コンテナレジストリ", "ダイジェストで保管", DEP, 206)
    f.card("led", 1290, 124, "ledger", "台帳", "部品と版の記録", MNG)
    f.card("dep", 980, 436, "pipeline", "prod-deploy 環境", "OIDC：prod-deploy\n署名と差分を検証", DEP, 206)
    f.card("orch", 1290, 436, "orch", "配信オーケスト\nレーター", "カナリアを進める", DEP)
    f.card("pr", 150, 590, "commit", "基盤変更の PR", "人の承認が必須", OPS)
    f.card("infra", 660, 590, "pipeline", "infra 環境", "OIDC の主体：infra", DEP, 214)
    f.card("cloud", 980, 590, "net", "ネットワーク、エッジ", "ストア、権限", RUN, 206)
    f.link("src:r", "asm:l"); f.link("asm:r", "build:l"); f.link("build:r", "reg:l", "イメージ、\nSBOM", at=(822, 98)); f.link("build:b", "sign:t", "成果物のダイジェスト", at=(680, 206)); f.link("sign:r", "reg:b:-50", "署名と来歴", [(930, 282)], at=(848, 272))
    f.link("build:t", "led:t", "ビルド時の記録", [(660, 62), (1290, 62)], at=(820, 56))
    f.link("reg:b:40", "dep:t:40", "ダイジェストと\n署名を検証", at=(1036, 262)); f.link("dep:r", "orch:l", "検証済み", at=(1138, 428))
    f.link("pr:r", "infra:l"); f.link("infra:r", "cloud:l", "適用", at=(822, 582))
    f.tags.append(f.text(1110, 586, "稼働中のトラフィック配分は", 12.5, SUB, 400, "start")); f.tags.append(f.text(1110, 604, "上書きしない", 12.5, SUB, 400, "start"))
    f.legend(LEG(OPS, MNG, DEP, RUN)); f.save()


def canary():
    f = Fig("canary-orchestration", "カナリアの待機と段階移行", 1240, 612)
    f.group(24, 26, 1192, 560, "CI の外（クラウド側）で動く", DEP, "#fff8fb")
    X = (140, 372, 604, 836, 1080)
    f.card("in", X[0], 110, "registry", "検証済みダイジェ\nストを受け取る", "", DEP, 190)
    f.card("lock", X[1], 110, "key", "排他ロックを取得", "コンポーネントごと", DEP, 190)
    f.card("start", X[2], 110, "app", "新版を起動", "配分は 0%", DEP, 190)
    f.card("step", X[3], 110, "split", "配分を変更", "標準：5→25→50%\n短い：25%", DEP, 190)
    f.card("wait", X[4], 110, "clock", "待機", "合成リクエストを\n増やす", DEP, 190)
    f.ask("judge", X[4], 262, "新旧を\n比べた結果", DEP, 190, 108)
    f.card("full", X[4], 410, "split", "100% に切り替え", "台帳を更新し、\n5 分見守る", DEP, 200)
    f.card("merge", X[3] - 40, 410, "branch", "main へマージ", "最小権限で実行", DEP, 200)
    f.card("rb", X[2] - 60, 530, "undo", "旧版 100% に戻す", "緊急時の補助は停止のまま", BAD, 230)
    f.card("wd", X[0] + 20, 530, "monitor", "独立ウォッチドッグ", "別の定期監視", DEP, 214)
    for a, b in zip(("in", "lock", "start", "step"), ("lock", "start", "step", "wait")): f.link(a + ":r", b + ":l")
    f.link("wait:b", "judge:t"); f.link("judge:l", "step:b", "合格・途中の段階", at=(910, 254))
    f.link("judge:b", "full:t", "合格・最後の段階", color=RUN); f.link("full:l", "merge:r", "悪化なし", at=(938, 400)); f.link("full:b", "rb:r:14", "見守りで悪化", [(1080, 544)], BAD, at=(1072, 500), anchor="end")
    f.link("judge:r", "rb:r", "不合格、または\n指標の遅れが\n上限を超過", [(1200, 262), (1200, 530)], BAD, at=(1192, 476), anchor="end")
    f.link("wd:r", "rb:l", "上限時間を超過", color=BAD, dash=True); f.save()


def canary_failure():
    f = Fig("canary-failure", "カナリアで外れたあとの流れ", 1240, 600)
    f.card("out", 130, 110, "warn", "基準を外れた", "見守りでの悪化も同じ", BAD, 206); f.card("back", 384, 110, "undo", "旧版に戻す", "同じ内容で\n1 回やり直す", DEP, 190)
    f.ask("q", 664, 110, "もう一度外れた。\n緊急とみなす条件が\nそろったか", MNG, 250, 132)
    f.card("split", 664, 296, "search", "更新を分ける", "原因の修正版を外し、\n残りを適用する", DEP, 216)
    f.ask("p", 384, 296, "前もって決めた\n方針は", OPS, 200, 104)
    f.card("keep", 130, 296, "clock", "旧版の部品のまま", "理由と期限を付けて残す", OPS, 214); f.card("win", 384, 460, "stop", "次のメンテナンス\n時間に適用する", "", DEP, 214)
    f.ask("ok", 1000, 110, "止めることを\n前もって\n承認したか", OPS, 200, 124)
    f.card("mt", 1000, 296, "stop", "メンテナンスに入る", "予告し、止めて適用する", DEP, 216); f.ask("v", 1000, 460, "確かめられたか", DEP, 200, 92)
    f.card("run", 690, 460, "app", "新版で再開", "", RUN, 180, 64); f.card("call", 1000, 556, "bell", "人を呼ぶ", "", BAD, 180, 56)
    f.link("out:r", "back:l"); f.link("back:r", "q:l"); f.link("q:b", "split:t", "いいえ", at=(690, 196)); f.link("q:r", "ok:l", "はい", color=BAD)
    f.link("split:l", "p:r"); f.link("p:l", "keep:r", "戻す", at=(264, 278)); f.link("p:b", "win:t", "メンテナンスに入る", at=(450, 380))
    f.link("ok:b", "mt:t", "承認あり、または補助", at=(1078, 206)); f.link("mt:b", "v:t"); f.link("v:l", "run:r", "はい", color=RUN); f.link("v:b", "call:t", "いいえ", color=BAD, at=(1030, 518)); f.link("ok:r", "call:r", "承認なし", [(1190, 110), (1190, 556)], BAD, at=(1184, 400), anchor="end")
    f.link("keep:b", "ok:l", "あとから緊急とみなす条件がそろった", [(130, 386), (844, 386), (844, 110)], BAD, True, at=(640, 378))
    f.link("win:r", "ok:l", "", [(560, 460), (560, 386), (844, 386), (844, 110)], BAD, True)
    f.legend(LEG(OPS, MNG, DEP, RUN) + [(BAD, "失敗したとき、危険が増したとき")]); f.save()


def scheduled_maintenance():
    f = Fig("scheduled-maintenance", "メンテナンス時間での自動適用", 1240, 560)
    f.group(24, 34, 1192, 130, "メンテナンス時間の前", DEP, "#fff8fb"); f.group(24, 206, 1192, 330, "前もって合意したメンテナンス時間", OPS, "#faf8ff", lx=180)
    X = (150, 460, 770, 1080)
    f.card("in", X[0], 104, "bug", "修正版を取り込む", "1 時間ごと", DEP, 210)
    f.card("build", X[1], 104, "build", "再ビルド、テスト", "影響を自動で確かめる", DEP, 220)
    f.card("cand", X[2], 104, "registry", "候補を用意", "締め切りは 1 時間前", DEP, 210)
    f.card("notice", X[3], 104, "bell", "実施を掲示", "締め切りに候補があれば", OPS, 226)
    f.card("stop", X[0], 290, "stop", "案内に切り替え、\n旧版を止める", "処理中は待つ", DEP, 216, 84)
    f.card("start", X[1], 290, "app", "新版を起動", "利用者には見せない", DEP, 210)
    f.card("test", X[2], 290, "check", "テスト用の経路で\n確かめる", "合成リクエスト", DEP, 216, 84)
    f.ask("ok", X[3], 290, "確かめられたか\n時間は足りるか", DEP, 214, 116)
    f.card("new", X[3], 470, "app", "新版で再開", "5 分見守り、記録する", RUN, 210)
    f.card("old", X[1], 470, "undo", "新版を止め、\n旧版で再開", "人に知らせ、記録する", BAD, 230, 84)
    f.link("new:l:22", "old:r:22", "見守り中に悪化", color=BAD, at=(870, 510))
    for a, b in zip(("in", "build", "cand"), ("build", "cand", "notice")): f.link(a + ":r", b + ":l")
    f.link("notice:b", "stop:t", "開始時刻", [(X[3], 184), (X[0], 184)], at=(620, 189))
    for a, b in zip(("stop", "start", "test"), ("start", "test", "ok")): f.link(a + ":r", b + ":l")
    f.link("ok:b", "new:t", "はい", color=RUN); f.n["edge"] = (X[3] - 50, 290, 0, 62)  # 分岐の左下の辺
    f.link("edge:b", "old:r", "いいえ", [(X[3] - 50, 400), (770, 400), (770, 470)], BAD, at=(880, 392))
    f.save()


def reference():
    """トップページの構成図。製品を決めず、役割の名前だけを書く。"""
    f = Fig("reference-architecture", "全体の構成", 1560, 1090)
    # オペレーション
    f.group(24, 32, 1512, 116, "オペレーション", OPS, "#faf8ff")
    f.card("rule", 200, 96, "rule", "前もって決めた条件", "更新の間隔、緊急、縮退", OPS, 272)
    f.card("resv", 500, 96, "clock", "予約と割り込み", "予告、メンテナンス時間", OPS, 262)
    f.card("duty", 800, 96, "user", "当番", "判断と承認", OPS, 220)
    f.card("log", 1090, 96, "metrics", "時間の記録と訓練", "結果で条件を見直す", OPS, 262)
    # 管理基盤
    f.group(24, 190, 1512, 124, "管理基盤", MNG, "#f7fbff")
    f.card("vuln", 150, 258, "bug", "脆弱性の情報", "悪用の一覧を含む", GRAY, 206)
    f.card("match", 420, 258, "search", "照合", "5 分ごと", MNG, 176)
    f.card("ledger", 670, 258, "ledger", "台帳（SBOM）", "部品、稼働中の版", MNG, 210)
    f.card("scan", 920, 258, "cspm", "スキャン", "イメージを毎日調べる", MNG, 220)
    f.card("obs", 1170, 258, "monitor", "観測、外形監視", "版ごとの指標", MNG, 212)
    f.card("note", 1416, 258, "bell", "通知", "知らせる、呼ぶ", MNG, 180)
    # デプロイ基盤
    f.group(24, 356, 1512, 124, "デプロイ基盤", DEP, "#fff8fb")
    f.card("fix", 150, 424, "sbom", "修正版", "イメージ、部品", GRAY, 206)
    f.card("ci", 420, 424, "build", "パイプライン", "再ビルド、検査、署名", DEP, 222)
    f.card("reg", 690, 424, "registry", "コンテナ\nレジストリ", "", DEP, 186)
    f.card("orch", 950, 424, "orch", "配信オーケスト\nレーター", "進めるか戻すか", DEP, 214, 88)
    f.card("ctl", 1210, 424, "split", "配信、停止・再開の\n制御", "版と配分を変える", DEP, 226, 88)
    f.card("ectl", 1436, 424, "waf", "エッジ\nの制御", "", DEP, 142)
    # 実行基盤とアプリ
    f.group(24, 524, 1512, 500, "実行基盤", RUN, "#f7fcf8")
    f.card("user", 128, 700, "user", "利用者", "", GRAY, 150)
    f.card("edge", 330, 700, "edge", "エッジ（WAF）", "検査、振り分け", RUN, 206)
    f.card("static", 330, 590, "static", "静的コンテンツ", "骨組み、代替表示、掲示", RUN, 206)
    f.group(476, 566, 690, 440, "閉じたネットワーク", GRAY, "#fff", "6 5")
    f.group(496, 604, 432, 382, "アプリ（コンテナ実行環境）", APP, "#fff9f4")
    f.card("auth", 604, 664, "idp", "認証プロキシ", "", APP, 186, 62)
    f.card("core", 604, 746, "app", "コア API", "", APP, 186, 62); f.card("cwork", 820, 746, "worker", "コア\nワーカー", "", APP, 186, 62)
    f.card("aux", 604, 850, "app", "補助 API", "", AUX, 186, 62); f.card("awork", 820, 850, "worker", "補助\nワーカー", "", AUX, 186, 62)
    f.card("box", 820, 940, "sandbox", "サンドボックス", "外部に出られない", AUX, 192, 62)
    f.card("fw", 1050, 940, "firewall", "外部通信の制御", "許可した宛先だけ", RUN, 206, 66)
    f.card("id", 1050, 664, "id", "専用の実行 ID", "必要な権限だけ", RUN, 206, 66)
    f.group(1196, 566, 320, 318, "マネージドサービス（事業者が更新）", RUN, "#fff")
    f.card("queue", 1356, 622, "queue", "キュー、イベント配信", "", RUN, 270, 54); f.card("db", 1356, 688, "db", "書き込み用の DB", "", RUN, 270, 54)
    f.card("read", 1356, 754, "read", "読み取りモデル", "", RUN, 270, 54); f.card("sec", 1356, 820, "key", "鍵とシークレットの保管", "", RUN, 270, 54)
    f.card("ext", 1356, 940, "edge", "外部サービス、IdP", "", GRAY, 270, 66)
    f.link("vuln:r", "match:l"); f.link("ledger:l", "match:r"); f.link("scan:l", "ledger:r"); f.link("obs:r", "note:l")
    f.link("fix:r", "ci:l"); f.link("ci:r", "reg:l"); f.link("reg:r", "orch:l"); f.link("orch:r", "ctl:l")
    f.link("rule:b", "match:t", via=[(200, 168), (420, 168)], color=OPS, dash=True); f.link("resv:b", "orch:t:-30", via=[(500, 168), (795, 168), (795, 344), (920, 344)], color=OPS, dash=True)
    f.link("note:t", "duty:r", via=[(1416, 168), (930, 168), (930, 96)], color=MNG)
    f.link("match:b", "ctl:t", "停止、緊急パッチ、WAF の強化を指示", via=[(420, 332), (1210, 332)], color=MNG, at=(640, 326))
    f.n["net"] = (1080, 566, 2, 2); f.n["edgetop"] = (440, 700, 2, 2)
    f.link("ctl:b", "net:t", "版を置き換える、止める", via=[(1210, 502), (1080, 502)], color=DEP, at=(970, 516))
    f.link("ectl:b", "edge:t:60", "WAF を強める", via=[(1436, 548), (452, 548), (452, 650), (390, 650)], color=DEP, at=(700, 542))
    f.link("user:r", "edge:l"); f.link("edge:t", "static:b")
    f.n["app"] = (497, 700, 2, 2); f.link("edge:r", "app:l")
    f.link("awork:b", "box:t")
    f.link("match:b:40", "ectl:t", via=[(460, 340), (1436, 340)], color=MNG); f.link("obs:b", "orch:t:40", via=[(1170, 348), (990, 348)], color=MNG)
    f.n["appr"] = (927, 746, 2, 2); f.n["mgd"] = (1197, 746, 2, 2); f.link("appr:r", "mgd:l", "閉じた接続", at=(1062, 738))
    f.n["appb"] = (927, 880, 2, 2); f.link("appb:r", "fw:t", via=[(1050, 880)]); f.link("fw:r", "ext:l")
    f.legend([(APP, "コア（自社で適用）"), (AUX, "補助（自社で適用）"), (RUN, "実行基盤"), (DEP, "デプロイ基盤"), (MNG, "管理基盤"), (OPS, "オペレーション")])
    f.save()


def operations_flow():
    f = Fig("operations-flow", "運用の流れ", 1560, 710)
    f.group(24, 34, 1512, 116, "平時に決めておく", OPS, "#faf8ff")
    f.card("a", 220, 98, "rule", "受け入れ条件", "満たせば、すべて適用する", OPS, 300)
    f.card("b", 560, 98, "bug", "緊急とみなす条件", "そろえば、相談なしで動く", OPS, 300)
    f.card("c", 900, 98, "clock", "メンテナンス時間", "止めて適用するアプリだけ", OPS, 300)
    f.card("d", 1270, 98, "user", "当番と、応答がないとき", "人が決める場面を絞る", OPS, 330)
    f.group(24, 196, 470, 312, "始まり方は 3 つ", MNG, "#f7fbff")
    f.card("n", 260, 256, "clock", "平常：1 時間ごと", "時刻が来る修正版をまとめて。至急は待たない", MNG, 390)
    f.card("r", 260, 350, "bell", "予告：人が予約する", "公開を待ち受け、すぐに始める", OPS, 390)
    f.card("e", 260, 444, "error", "緊急：悪用を確認した", "補助を止め、すぐに始める", BAD, 390)
    f.group(536, 196, 1000, 312, "流れは 1 つ。検査とテストは省かない", DEP, "#fff8fb")
    f.card("s1", 660, 350, "build", "再ビルド", "稼働中のコミットに\n修正版だけを足す", DEP, 214, 92)
    f.card("s2", 900, 350, "check", "検査とテスト", "影響を自動で\n確かめる", DEP, 204, 92)
    f.card("w1", 1180, 256, "split", "少しずつ切り替える", "新旧が混在できる", DEP, 284)
    f.card("w2", 1180, 350, "stop", "止めて直す", "補助の緊急。先に止める", DEP, 284)
    f.card("w3", 1180, 444, "clock", "決めた時間に止めて置換", "新旧が混在できない", DEP, 284)
    f.card("ok", 1430, 350, "monitor", "指標で判定", "進めるか戻すか", DEP, 188, 80)
    f.group(24, 556, 1512, 128, "終わったら", OPS, "#faf8ff")
    f.card("g", 1330, 624, "app", "新版で稼働", "台帳に記録する", RUN, 250)
    f.card("ng", 1000, 624, "undo", "旧版に戻す", "先に止めた場合は、止めたまま直す", BAD, 330)
    f.card("rec", 604, 624, "metrics", "時間を記録し、目標と比べる", "週 1 回、止めて再開する訓練もする", OPS, 370)
    f.card("rev", 200, 624, "rule", "決めたことを見直す", "", OPS, 270)
    f.n["in"] = (537, 350, 2, 2)
    for k in ("n", "e"): f.link(k + ":r", "in:l", via=[(514, f.n[k][1]), (514, 350)])
    f.link("r:r", "in:l"); f.link("s1:r", "s2:l")
    for k in ("w1", "w3"): f.link("s2:r", k + ":l", via=[(1018, 350), (1018, f.n[k][1])])
    f.link("s2:r", "w2:l")
    for k in ("w1", "w3"): f.link(k + ":r", "ok:t" if k == "w1" else "ok:b:-30", via=[(1430, f.n[k][1])] if k == "w1" else [(1400, f.n[k][1])])
    f.link("w2:r", "ok:l"); f.link("ok:b:30", "g:t", "合格", via=[(1460, 530), (1330, 530)], color=RUN, at=(1490, 470)); f.link("ok:b:10", "ng:t", "不合格", via=[(1440, 526), (1000, 526)], color=BAD, at=(1120, 541))
    f.link("ng:l", "rec:r"); f.link("rec:l", "rev:r"); f.link("g:b", "rec:b", via=[(1330, 674), (604, 674)])
    f.link("rev:t", "a:b:-150", via=[(200, 536), (12, 536), (12, 168), (70, 168)], color=OPS, dash=True)
    f.save()


def announced():
    f = Fig("announced-updates", "予告された修正版の予約", 1400, 720)
    f.group(24, 34, 1352, 128, "予告を受け取ったら（人が行う）", OPS, "#faf8ff")
    f.group(24, 206, 1352, 128, "公開までに済ませる", OPS, "#faf8ff", lx=190); f.group(24, 378, 1352, 316, "公開されたら（自動で進む）", DEP, "#fff8fb", lx=190)
    X = (170, 500, 850, 1200)
    f.card("p1", X[0], 102, "bell", "公式の予告を確かめる", "SNS だけでは動かない", OPS, 262); f.card("p2", X[1], 102, "ledger", "台帳で対象を調べる", "部品を含むコンポーネント", OPS, 280)
    f.card("p3", X[2], 102, "clock", "予約を登録する", "対象、時刻、方法", OPS, 262); f.card("p4", X[3], 102, "user", "別の人が承認する", "コアか全体を止めるときだけ", OPS, 262)
    f.card("q1", X[0], 274, "queue", "たまった更新を適用", "当日の差分を小さくする", DEP, 262); f.card("q2", X[1], 274, "branch", "機能リリースを止める", "切り替えの重なりを防ぐ", DEP, 280)
    f.card("q3", X[2], 274, "build", "組み立てとテストを試す", "いまの版で 1 回通す", DEP, 280); f.card("q4", X[3], 274, "bell", "担当者と掲示を用意", "掲示は、止める場合だけ", OPS, 262)
    f.card("r1", X[0], 520, "search", "5 分ごとに調べる", "早まっても延びても同じ", DEP, 262); f.card("r2", X[1], 520, "check", "再ビルド、テスト", "ふだんと同じ検査", DEP, 250)
    f.card("s1", X[2], 454, "split", "短いカナリア", "補助、コアの順", DEP, 280); f.card("s2", X[2], 586, "stop", "臨時のメンテナンス時間", "混在できないコア", DEP, 280)
    f.card("end", X[3], 520, "metrics", "予約を閉じ、記録する", "機能リリースを再開する", OPS, 272)
    f.card("late", X[0], 644, "clock", "公開が延びたら", "掲示を直し、調べ続ける", GRAY, 262, 66); f.card("emg", X[1] + 10, 644, "error", "通らない、悪用された", "人が決める、緊急に切り替える", BAD, 290, 66)
    for k in "pq":
        for i in (1, 2, 3): f.link(f"{k}{i}:r", f"{k}{i + 1}:l")
    f.link("p4:b", "q1:t", "承認", via=[(X[3], 184), (X[0], 184)], at=(700, 189)); f.link("q4:b", "r1:t", "準備と並行して、登録したときから調べる", via=[(X[3], 356), (X[0], 356)], at=(700, 361), dash=True)
    f.link("r1:r", "r2:l", "見つけた", at=(336, 508))
    for k in ("s1", "s2"): f.link("r2:r", k + ":l", via=[(664, 520), (664, f.n[k][1])]); f.link(k + ":r", "end:l", via=[(1026, f.n[k][1]), (1026, 520)])
    f.link("r1:b", "late:t", dash=True); f.link("r2:b:10", "emg:t", color=BAD, dash=True)
    f.save()


def precautionary():
    f = Fig("precautionary-maintenance", "念のため先に止める", 1400, 600)
    f.group(24, 34, 1352, 128, "人が決めて、承認しておく", OPS, "#faf8ff"); f.group(24, 206, 1352, 368, "止めて待つ（必ず期限を決める）", DEP, "#fff8fb", lx=720)
    X = (170, 500, 850, 1200)
    f.card("a", X[0], 102, "error", "影響を見積もる", "とても大きいと考えた", OPS, 262); f.card("b", X[1], 102, "user", "停止を承認する", "対象、開始、期限", OPS, 262)
    f.card("c", X[2], 102, "bell", "掲示する", "あとから時刻を変えられる", OPS, 280); f.card("d", X[3], 102, "stop", "公開の前に止める", "案内に切り替える", DEP, 262)
    f.card("w", X[0], 370, "search", "止めて待つ", "5 分ごとの確認は続ける", DEP, 262); f.ask("q", X[1], 370, "期限までに\n公開されたか", DEP, 220, 116)
    f.card("y", X[2], 288, "build", "再ビルド、テスト、適用", "止めたまま確かめる", DEP, 280); f.card("yy", X[3], 288, "app", "新版で再開", "掲示を消す", RUN, 262)
    f.ask("s", X[2], 470, "危険が\n増えていないか", DEP, 240, 106); f.card("n", X[3], 510, "undo", "旧版で再開", "掲示を消し、計画し直す", GRAY, 262); f.card("x", X[3], 400, "warn", "再開せず、人が決める", "応答があるまで呼ぶ", BAD, 262)
    for p, q in ("ab", "bc"): f.link(p + ":r", q + ":l")
    f.link("c:r", "d:l", "時刻", at=(1030, 92)); f.link("d:b", "w:t", via=[(X[3], 184), (X[0], 184)]); f.link("w:r", "q:l")
    f.link("q:t", "y:l", "公開された", via=[(X[1], 288)], color=RUN, at=(600, 280)); f.link("q:b", "s:l", "公開されない", via=[(X[1], 470)], at=(610, 462))
    f.link("y:r", "yy:l", "合格", color=RUN); f.link("y:b", "x:l:-14", "不合格", via=[(X[2], 386)], color=BAD, at=(940, 378)); f.link("s:r", "x:l:14", "増えた、分からない", via=[(1026, 470), (1026, 414)], color=BAD, at=(1016, 440), anchor="end"); f.link("s:b", "n:l:26", "増えていない", via=[(X[2], 536)], at=(960, 556)); f.save()


def update_schedule():
    f = Fig("update-schedule", "適用の時期が決まる流れ", 1400, 640)
    f.card("adv", 150, 110, "file", "審査された勧告", "修正版が載った", GRAY, 220); f.card("cmp", 440, 110, "search", "中身を確かめる", "中身の比較、\n悪意のある版の一覧", MNG, 230, 88)
    f.ask("q", 740, 110, "至急か", MNG, 190, 100); f.card("go", 1220, 110, "split", "短いカナリアで適用", "次の定期更新を待たない", DEP, 280)
    f.card("hold", 440, 290, "warn", "自動の適用を止める", "人に知らせる", BAD, 230)
    f.card("rule", 740, 290, "rule", "ワークロードの基準", "公開から 24 時間以内の\n時刻を決める", OPS, 256, 88)
    f.group(200, 408, 1176, 160, "適用予定の一覧。決まったら人に知らせる", OPS, "#faf8ff")
    f.card("wait", 740, 500, "ledger", "時刻を待つ", "再ビルドとテストは\n先に済ませる", MNG, 230, 88)
    f.card("man", 370, 500, "user", "人が変える", "前倒し、延期、見送り。\n何もしなくても進む", OPS, 264, 88)
    f.card("reg", 1220, 500, "clock", "次の定期更新で適用", "1 時間ごとにまとめる", DEP, 280)
    f.link("adv:r", "cmp:l"); f.link("cmp:r", "q:l", "問題なし", at=(600, 100)); f.link("cmp:b", "hold:t", "変化か報告がある", color=BAD, at=(450, 200), anchor="start")
    f.link("q:r", "go:l", "はい", color=BAD); f.link("q:b", "rule:t", "いいえ", at=(750, 206), anchor="start"); f.link("rule:b", "wait:t")
    f.link("man:r", "wait:l"); f.link("wait:r", "reg:l", "次の回までに時刻が来る", at=(975, 520))
    f.link("wait:r:-24", "go:b", "至急に変わった、前倒しした", [(1000, 476), (1000, 250), (1220, 250)], BAD, True, at=(1110, 240))
    f.legend(LEG(OPS, MNG, DEP) + [(BAD, "止めたもの、急ぐもの")]); f.save()


def runtime():
    f = Fig("app-components", "標準構成のコンポーネント", 1500, 830)
    V, ST = MNG, "#558b2f"
    f.card("user", 116, 356, "user", "利用者", "", GRAY, 140, 64)
    f.card("edge", 292, 356, "edge", "エッジ", "WAF、振り分け", V, 156)
    A, Q, W, D, R = 510, 728, 940, 1156, 1366
    w = 180
    f.card("auth", A, 90, "app", "認証プロキシ", "コア", APP, w)
    f.card("static", A, 200, "static", "静的コンテンツ", "骨組み、代替表示", ST, w)
    f.card("core", A, 320, "app", "コア API", "書き込み受付", APP, w); f.card("auxb", A, 450, "app", "補助 API B", "参照、書き込み受付", AUX, w)
    f.card("auxa", A, 700, "app", "補助 API A", "参照", AUX, w)
    f.card("q1", Q, 320, "queue", "コアキュー", "", V, 160); f.card("q2", Q, 450, "queue", "補助キュー", "", V, 160)
    f.card("w1", W, 320, "worker", "コアワーカー", "", APP, 172); f.card("w2", W, 450, "worker", "補助ワーカー", "", AUX, 172)
    f.card("sb", W, 556, "sandbox", "サンドボックス", "危険な入力の解析", AUX, 176)
    f.card("d1", D, 320, "db", "コアの DB", "書き込み用", V, 164); f.card("d2", D, 450, "db", "補助の DB", "書き込み用", V, 164)
    f.card("r1", R, 320, "worker", "コアのリレー", "アウトボックス", APP, 170); f.card("r2", R, 450, "worker", "補助のリレー", "アウトボックス", AUX, 170)
    f.card("bus", R, 660, "bus", "イベント配信", "", V, 170); f.card("pj", D - 60, 660, "worker", "投影ワーカー", "コンポーネント別", AUX, 178)
    f.card("mb", Q + 20, 620, "read", "読み取りモデル B", "", V, 188, 64); f.card("ma", Q + 20, 700, "read", "読み取りモデル A", "", V, 188, 64)
    f.card("exp", D, 200, "clock", "静的書き出しジョブ", "定期実行", AUX, 196)
    f.link("user:r", "edge:l")
    for k in ("auth", "static", "core", "auxb", "auxa"):
        f.link("edge:r", k + ":l", via=[(394, 356), (394, f.n[k][1])])
    for i in "12":
        f.link({"1": "core", "2": "auxb"}[i] + ":r", f"q{i}:l"); f.link(f"q{i}:r", f"w{i}:l"); f.link(f"w{i}:r", f"d{i}:l"); f.link(f"d{i}:r", f"r{i}:l")
    f.link("w2:b", "sb:t"); f.link("r2:b", "bus:t"); f.link("r1:r", "bus:r", via=[(1464, 320), (1464, 660)]); f.link("bus:l", "pj:r")
    f.link("pj:l:-10", "mb:r", via=[(920, 650), (920, 620)]); f.link("pj:l:10", "ma:r", via=[(920, 670), (920, 700)])
    f.link("auxb:b", "mb:l", via=[(510, 620)]); f.link("auxa:r", "ma:l")
    f.link("d1:t", "exp:b", dash=True); f.link("exp:l:-8", "static:r:-8", "定期的に書き出す", dash=True, at=(740, 184))
    f.link("mb:t:70", "exp:l:14", via=[(818, 560), (834, 560), (834, 214)], dash=True)
    for i, k in enumerate(("edge", "static", "core", "w1", "sb", "pj", "exp"), 1):
        f.num(k, i)
    f.legend([(APP, "コア（自社でパッチを適用）"), (AUX, "補助、内部ワーカー、ジョブ（自社でパッチを適用）"), (V, "マネージドサービス（事業者が適用）"), (ST, "静的なファイル")], 800)
    f.save()


def platform():
    f = Fig("runtime-platform", "実行基盤の構成", 1280, 622)
    f.card("user", 116, 230, "user", "利用者", "", GRAY, 140, 64)
    f.card("waf", 316, 230, "waf", "エッジ", "WAF の検査\n経路の振り分け", RUN, 176, 84); f.card("static", 316, 92, "static", "静的コンテンツ", "", RUN, 176, 64)
    f.group(440, 72, 476, 480, "閉じたネットワーク", GRAY, "#fff", "6 4")
    f.group(462, 112, 432, 206, "アプリ用の区画（コンテナ実行環境）", APP, "#fff9f4")
    f.card("pub", 572, 230, "app", "公開するコンテナ", "エッジからだけ届く", APP, 196); f.card("inn", 788, 230, "worker", "内部のコンテナ", "外からは届かない", APP, 188)
    f.group(462, 352, 206, 178, "サンドボックス用", APP, "#fff9f4"); f.card("sb", 565, 446, "sandbox", "サンドボックス", "外にも DB にも\n出られない", APP, 180, 88)
    f.group(690, 352, 204, 178, "外への出口", RUN, "#f6fcf8"); f.card("fw", 792, 446, "firewall", "外部通信の制御", "許可表の宛先\nだけを通す", RUN, 180, 88)
    f.group(954, 72, 300, 236, "マネージドサービス", RUN, "#f6fcf8")
    f.card("db", 1104, 126, "db", "書き込み用の DB", "", RUN, 250, 58); f.card("rm", 1104, 196, "read", "読み取りモデル", "", RUN, 250, 58)
    f.card("q", 1104, 266, "queue", "キュー、イベント配信", "", RUN, 250, 58); f.group(954, 352, 300, 200, "許可した宛先", GRAY, "#fff", "6 4"); f.card("idp", 1104, 412, "idp", "認証基盤", "外部の IdP", RUN, 250, 64)
    f.card("ext", 1104, 494, "net", "外部サービス", "", GRAY, 250, 64); f.n["ok"] = (1104, 446, 300, 200); f.n["apg"] = (678, 215, 432, 206); f.n["net"] = (678, 312, 476, 480)
    f.card("id", 210, 400, "id", "専用の実行 ID", "すべてのコンテナに\n別々の ID を割り当てる", RUN, 240, 84); f.card("kv", 210, 504, "key", "シークレットの保管", "クラウドへの認証には、\n長期の鍵を使わない", RUN, 240, 84)
    f.link("user:r", "waf:l"); f.link("waf:t", "static:b"); f.link("waf:r", "pub:l")
    f.n["ms"] = (1104, 190, 300, 236); f.link("apg:r:15", "ms:l:40", "閉じた接続", at=(918, 252)); f.link("inn:b:-60", "sb:t:40", "危険な入力", via=[(728, 334), (605, 334)], at=(666, 340))
    f.link("apg:b:114", "fw:t"); f.link("fw:r", "ok:l")
    f.link("id:r", "net:l:88", "必要な権限\nだけを与える", dash=True, at=(384, 362))
    for i, k in enumerate(("waf", "pub", "db", "sb", "fw", "id"), 1):
        f.num(k, i)
    f.legend([(RUN, "実行基盤"), (APP, "アプリ（実行基盤の上で動く）")], 612); f.save()


def delivery():
    f = Fig("delivery-overview", "修正版が本番に届くまで", 1240, 460)
    f.card("base", 128, 90, "bug", "修正版の公開", "ベースイメージ\nライブラリ", GRAY, 190); f.card("dev", 128, 330, "code", "機能の変更", "", GRAY, 190)
    f.card("sec", 368, 90, "pipeline", "セキュリティ\nレーン", "", DEP, 190); f.card("feat", 368, 330, "pipeline", "機能レーン", "", DEP, 190)
    f.card("reg", 606, 330, "registry", "コンテナ\nレジストリ", "", DEP, 178)
    f.card("old", 880, 76, "app", "旧版", "稼働中", GRAY, 170); f.card("split", 880, 204, "split", "配信制御", "新旧の配分", DEP, 170)
    f.card("new", 880, 330, "app", "新版", "", RUN, 170); f.card("judge", 1142, 204, "metrics", "観測と判定", "新旧を比べる", MNG, 164)
    f.link("base:r", "sec:l"); f.link("dev:r", "feat:l"); f.link("sec:r", "reg:t"); f.link("feat:r", "reg:l")
    f.link("reg:r", "new:l", "ダイジェスト\nで指定", at=(745, 306)); f.link("split:t", "old:b", "100% → 0%"); f.link("split:b", "new:t", "5% → 100%")
    f.link("old:r", "judge:t"); f.link("new:r", "judge:b"); f.link("judge:l", "split:r", "進める・戻す", at=(1012, 194))
    f.legend(LEG(MNG, DEP, RUN)); f.save()


def patch():
    f = Fig("patch-workflow", "標準のカナリアで修正版を適用する流れ", 1240, 640)
    f.card("X", 940, 62, "bell", "中止して通知", "", BAD, 176, 60)
    f.card("A", 116, 200, "search", "更新を検知", "", DEP, 164); f.card("B", 340, 200, "commit", "稼働中のコミット\nを特定", "", DEP, 194)
    f.card("C", 578, 200, "build", "再ビルド", "そのコミットに\nパッチだけを足す", DEP, 194)
    f.ask("D", 812, 200, "変更は許可した\nファイルだけか", DEP, 206); f.ask("E", 1090, 200, "脆弱性の検査と\nテストに通るか", DEP, 206)
    f.card("F", 1090, 386, "app", "新版を起動", "配分は 0%", DEP, 180); f.ask("G", 812, 386, "5→25→50%\n段階ごとに比べる", DEP, 226, 118)
    f.card("H", 548, 386, "split", "100% に切り替え", "5 分見守る", DEP, 196); f.card("I", 268, 386, "branch", "main に取り込む", "パッチのコミット", DEP, 200)
    f.card("R", 812, 536, "undo", "旧版 100% に戻す", "", BAD, 204, 64); f.card("S", 1090, 536, "bell", "更新を分け、原因を\n外して残りを適用", "", BAD, 210)
    for a, b in ("AB", "BC", "CD"): f.link(a + ":r", b + ":l")
    f.link("D:r", "E:l", "はい"); f.link("D:t", "X:l", "いいえ", [(812, 62)], BAD, at=(804, 100), anchor="end"); f.link("E:t", "X:r", "いいえ", [(1090, 62)], BAD, at=(1098, 100), anchor="start")
    f.link("E:b", "F:t", "はい"); f.link("F:l", "G:r"); f.link("G:l", "H:r", "基準内", color=RUN); f.link("H:l", "I:r"); f.link("G:b", "R:t", "基準を外れた", color=BAD)
    f.link("R:l", "B:b", "1 回目は、同じ内容で再試行", [(410, 536), (410, 290), (340, 290)], at=(560, 528)); f.link("R:r", "S:l", "2 回目", color=BAD)
    f.legend(LEG(DEP) + [(BAD, "失敗したとき")]); f.save()


def stop_trigger():
    f = Fig("stop-trigger", "台帳から停止までの流れ", 1240, 560)
    f.card("build", 130, 70, "pipeline", "ビルド", "", DEP, 200, 64); f.card("sw", 130, 166, "split", "配信制御", "", DEP, 200, 64)
    f.card("feed", 130, 300, "bug", "脆弱性の情報", "悪用の情報", GRAY, 200)
    f.card("tool", 130, 446, "cspm", "スキャン", "1 日ごと", MNG, 200)
    f.card("led", 516, 118, "ledger", "台帳", "部品、稼働中の版", MNG, 200); f.card("match", 516, 300, "search", "照合", "5 分ごと", MNG, 200)
    f.card("close", 964, 226, "stop", "停止して、緊急パッチの適用を始める", "停止・再開の制御", DEP, 320); f.card("start", 964, 356, "build", "緊急パッチの適用を始め、\n人に知らせる", "", DEP, 320)
    f.card("human", 964, 446 + 14, "bell", "人に知らせ、台帳を直す", "", OPS, 320, 64)
    f.link("build:r", "led:l:-12", "部品の一覧", at=(312, 62)); f.link("sw:r", "led:l:12", "稼働中のダイジェスト", at=(308, 184))
    f.link("led:b", "match:t"); f.link("feed:r", "match:l"); f.link("match:r:-12", "close:l", "補助", color=DEP, at=(740, 218)); f.link("match:r:12", "start:l", "コア", color=DEP, at=(740, 378))
    f.link("tool:r", "human:l", "食い違い", via=[(420, 446), (420, 460)], at=(620, 452)); f.link("tool:r:-14", "led:l:28", "漏れを補う", via=[(388, 432), (388, 146)], at=(380, 380), anchor="end")
    f.legend(LEG(OPS, MNG, DEP)); f.save()


def matching():
    f = Fig("matching", "照合の流れ", 1240, 560)
    f.card("build", 122, 70, "pipeline", "ビルド", "", DEP, 190, 64); f.card("sw", 122, 166, "split", "配信制御", "", DEP, 190, 64)
    f.card("vul", 122, 306, "bug", "脆弱性の情報", "", GRAY, 190, 64); f.card("kev", 122, 402, "warn", "公的な悪用の\n一覧と評価", "", GRAY, 190, 64)
    f.card("led", 408, 118, "ledger", "台帳", "", MNG, 170); f.card("copy", 408, 354, "db", "手元のコピー", "", MNG, 170)
    f.card("hit", 622, 236, "search", "該当する脆弱性を\n調べておく", "台帳の部品と照合", MNG, 196)
    f.ask("j", 862, 236, "悪用か攻撃コードが\n確かめられ、\n条件がそろうか", MNG, 236, 124)
    f.card("rule", 862, 420, "rule", "除外ルール", "理由と期限つき", OPS, 184)
    f.card("act", 1118, 80, "stop", "停止、緊急パッチ", "", DEP, 196); f.card("human", 1118, 236, "bell", "人に知らせる", "", OPS, 196); f.card("reg", 1118, 392, "clock", "時刻を決めて適用", "24 時間以内", DEP, 196)
    f.link("build:r", "led:l:-12", "SBOM と署名", at=(270, 60)); f.link("sw:r", "led:l:12", "稼働中の版", at=(270, 186))
    f.link("vul:r", "copy:l:-12"); f.link("kev:r", "copy:l:12"); f.link("led:r", "hit:t"); f.link("copy:r", "hit:b"); f.link("hit:r", "j:l")
    f.link("rule:t", "j:b"); f.link("j:t", "act:l", "そろう", color=DEP, at=(940, 72))
    f.link("j:r", "human:l"); f.tags += [f.text(1118, 292, "確かめられたが、そろわない", 11.5, SUB), f.text(1118, 308, "か、決められないとき", 11.5, SUB)]
    f.link("j:r:0", "reg:l", "確かめられて\nいない", [(996, 236), (996, 392)], at=(988, 336), anchor="end")
    f.legend(LEG(OPS, MNG, DEP)); f.save()


def states():
    f = Fig("component-states", "コンポーネントの稼働状態", 1240, 372)
    y, h = 220, 104
    f.card("run", 190, y, "app", "稼働中", "本番用の経路に\nつながっている", RUN, 210, h, "#f4fcf6"); f.card("stop", 630, y, "stop", "停止中", "どの経路にも\nつながっていない", BAD, 210, h, "#fff8f8")
    f.card("chk", 1060, y, "check", "確認中", "テスト用の経路だけに\nつながっている", MNG, 220, h, "#f5faff")
    f.link("run:r:-24", "stop:l:-24", "悪用中の脆弱性が見つかった", color=BAD, at=(410, 168)); f.tags.append(f.text(410, 186, "再開したあとに悪化した", 12, BAD, 700, "middle", True))
    f.link("stop:l:26", "run:r:26", "人が再開を決めた", at=(410, 268)); f.link("stop:r:-24", "chk:l:-24", "新版が起動した", at=(842, 186))
    f.link("chk:l:26", "stop:r:26", "確かめられなかった", color=BAD, at=(842, 268)); f.link("chk:t", "run:t", "確かめられた（人の承認を待たずに再開する）", [(1060, 70), (190, 70)], RUN, at=(630, 60))
    f.tags.append(f'<circle cx="190" cy="340" r="8" fill="{INK}"/>'); f.n["s"] = (190, 340, 0, 16); f.link("s:t", "run:b"); f.tags.append(f.text(208, 345, "はじめの状態", 12, SUB, 400, "start"))
    f.save()


def data_sync():
    f = Fig("data-sync", "書き込みから読み取りモデルへの反映", 1240, 520)
    f.card("api", 122, 96, "app", "受付 API", "", APP, 180); f.card("wq", 352, 96, "queue", "書き込みキュー", "", RUN, 184); f.card("ww", 586, 96, "worker", "書き込みワーカー", "", APP, 196)
    f.card("db", 846, 96, "db", "書き込み用の DB", "業務表と\nアウトボックス表", RUN, 200); f.card("relay", 1112, 96, "worker", "アウトボックス\nリレー", "内部", APP, 196)
    f.card("bus", 1112, 264, "bus", "イベント配信", "トピックと\nサブスクリプション", RUN, 206); f.card("dlq", 1112, 414, "queue", "デッドレター", "", RUN, 196)
    for k, y in (("A", 264), ("B", 414)):
        f.card("p" + k, 800, y, "worker", "投影ワーカー", f"コンポーネント {k}", APP, 188); f.card("r" + k, 480, y, "read", "読み取りモデル", f"コンポーネント {k}", RUN, 194); f.card("a" + k, 160, y, "app", "読み取り API", f"コンポーネント {k}", APP, 188)
        f.link(f"p{k}:l", f"r{k}:r", "条件付き Upsert"); f.link(f"r{k}:l", f"a{k}:r", "参照")
    f.link("api:r", "wq:l"); f.link("wq:r", "ww:l"); f.link("ww:r", "db:l"); f.tags.append(f.text(716, 48, "1 トランザクションで更新", 12, "#343a40", 700, "middle", True))
    f.link("relay:l", "db:r", "未送信行", at=(980, 74)); f.tags.append(f.text(980, 90, "を取得", 12, "#343a40", 700, "middle", True)); f.link("relay:b", "bus:t", "少なくとも 1 回配信", at=(1102, 186), anchor="end")
    f.link("bus:b", "dlq:t", "処理に失敗し続けた分", at=(1104, 344), anchor="end"); f.link("bus:l", "pA:r"); f.link("bus:l", "pB:r", via=[(950, 264), (950, 414)])
    f.legend([(APP, "自社のコンテナ"), (RUN, "マネージドサービス")]); f.save()


def rebuild():
    f = Fig("read-model-rebuild", "読み取りモデルの全量再構築", 1240, 540)
    X = (150, 450, 760, 1082)
    f.card("A", X[0], 86, "read", "新世代の空の\nストアを作る", "", RUN, 210); f.card("B", X[1], 86, "worker", "新世代の投影ワーカー\nを先につなぐ", "イベント配信へ接続", APP, 230)
    f.card("C", X[2], 86, "db", "過去分を読み出す", "再構築ジョブが書き込み用\nの DB から速度を抑えて取得", APP, 236); f.card("D", X[3], 86, "read", "新世代へ流し込む", "版番号を比べる\n条件付き Upsert", APP, 220)
    f.ask("E", X[3], 270, "件数、サンプル、\n合成リクエストで\n確かめる", GRAY, 230, 132)
    f.card("F", X[2] - 20, 270, "split", "参照先を切り替える", "読み取り API", APP, 220); f.card("G", X[1] - 70, 270, "clock", "旧世代と旧投影ワーカー\nを 24 時間残して削除", "サブスクリプションも解除", RUN, 246)
    f.card("X", X[3], 432, "bell", "切り替えを中止", "新世代を破棄して通知", BAD, 220)
    for a, b in ("AB", "BC", "CD"): f.link(a + ":r", b + ":l")
    f.link("D:b", "E:t"); f.link("E:l", "F:r", "合格", color=RUN); f.link("F:l", "G:r"); f.link("E:b", "X:t", "不合格", color=BAD)
    f.legend([(APP, "自社のコンテナ"), (RUN, "マネージドサービス"), (BAD, "失敗したとき")]); f.save()


def frontend():
    f = Fig("frontend-loading", "ページの骨組みが領域を出し分ける流れ", 1240, 344)
    f.card("sh", 140, 150, "browser", "ページの骨組み", "最小限の制御", APP, 210); f.card("st", 450, 150, "file", "稼働状態のファイル", "キャッシュは 10 秒まで", MNG, 220)
    f.card("ch", 800, 90, "module", "コンポーネント別\nチャンク", "必要なときに読み込む", APP, 220); f.card("api", 1100, 90, "app", "対象の API", "", APP, 180)
    f.card("fb", 800, 280, "static", "代替表示", "静的なデータ", GRAY, 220)
    f.link("sh:r", "st:l", "読む"); f.link("st:r", "ch:l", "稼働中", [(620, 150), (620, 90)], RUN, at=(655, 80)); f.link("ch:r", "api:l", "呼ぶ")
    f.link("st:r", "fb:l:-14", "停止中・確認中", [(620, 150), (620, 266)], BAD, at=(630, 222), anchor="start"); f.link("sh:b", "fb:l:14", "2 秒以内に応答がない", [(140, 294)], BAD, at=(360, 286))
    f.save()


def frontend_release():
    f = Fig("frontend-release", "画面側のコードを置き換える流れ", 1240, 560)
    X = (150, 460, 770, 1082)
    f.card("A", X[0], 86, "commit", "稼働中のコミットを\n特定", "リリースダイジェストから", DEP, 236); f.card("B", X[1], 86, "build", "再ビルド", "パッチを適用する", DEP, 210)
    f.card("C", X[2], 86, "sbom", "署名して記録を作る", "リリースマニフェスト\n実行時 SBOM", DEP, 224); f.card("D", X[3], 86, "static", "資産を追記する", "検証用 index.html は\n別のパスへ置く", DEP, 220)
    f.ask("E", X[3], 270, "テスト用の経路で\n合成ブラウザー\n検証", DEP, 230, 132)
    f.card("F", X[2], 270, "split", "index.html を\n置き換える", "台帳を更新", DEP, 214); f.ask("G", X[1], 270, "5 分間、ブラウザーの\nエラー率を見る", MNG, 250, 124)
    f.card("H", X[0], 270, "rule", "許可する版を記録", "緊急パッチのときだけ\n稼働状態に書く", DEP, 220)
    f.card("R", X[1], 442, "undo", "戻すか、止めて直す", "定期更新は直前の版へ戻す\n緊急は影響範囲で分ける", BAD, 236); f.card("X", X[3], 442, "bell", "配置を中止して通知", "", BAD, 220)
    for a, b in ("AB", "BC", "CD"): f.link(a + ":r", b + ":l")
    f.link("D:b", "E:t"); f.link("E:l", "F:r", "合格", color=RUN); f.link("F:l", "G:r"); f.link("G:l", "H:r", "正常", color=RUN); f.link("G:b", "R:t", "悪化", color=BAD); f.link("E:b", "X:t", "不合格", color=BAD)
    f.legend(LEG(MNG, DEP) + [(BAD, "失敗したとき")]); f.save()


def auth():
    f = Fig("auth-sequence", "サインインと API 呼び出しの流れ", 1240, 856)
    who = [("browser", "ブラウザー"), ("edge", "エッジ（WAF）"), ("app", "auth-handler"), ("idp", "外部 IdP"), ("key", "auth-handler の公開鍵"), ("app", "業務 API")]
    X = [110 + i * 204 for i in range(6)]
    msgs = [(0, 1, "/auth/login", 0), (1, 2, "転送", 0), (2, 0, "state、nonce、code_verifier（短命の暗号化 Cookie）", 1), (2, 3, "認可コードを要求", 0), (3, 2, "認可コード", 1),
            (2, 3, "トークンを交換", 0), (3, 2, "ID・更新トークン", 1), (2, 2, "IdP の JWKS で ID トークンを検証し、自前の鍵で署名する", 0), (2, 0, "__Host-session と __Secure-refresh", 1), None,
            (0, 1, "/api/…（Cookie）", 0), (1, 5, "転送", 0), (5, 4, "公開鍵を取得", 0), (5, 5, "ローカルで検証", 0), (5, 0, "応答", 1)]
    y = 166; first = y - 34; ys = []
    for m in msgs:
        ys.append(y); y += 58 if m is None else 44
    f.group(20, first, 1200, ys[9] - first - 6, "サインイン", MNG, "#f7fbff", lx=104); f.group(20, ys[9] + 12, 1200, y - ys[9] - 34, "API の呼び出し", RUN, "#f6fcf8", lx=104)
    for (ic, n), x in zip(who, X):
        f.lines.append(f'<path d="M{x},108 V{y - 26}" stroke="#adb5bd" stroke-width="1.5" stroke-dasharray="5 5"/>')
        f.front.append(f'<rect x="{x - 92}" y="20" width="184" height="76" rx="8" fill="#fff" stroke="#868e96" stroke-width="1.6"/>')
        f.front.append(f.icon(ic, x - 16, 27, 32)); f.front.append(f.text(x, 84, n, 13.5, INK, 700))
    f.cols[MNG] = "a0"; f.cols[RUN] = "a1"
    for i, (m, yy) in enumerate(zip(msgs, ys)):
        if not m: continue
        a, b, s, back = m; c = MNG if i < 9 else RUN; mk = f.cols[c]; d = ' stroke-dasharray="7 4"' if back else ""
        if a == b:
            side = -1 if a == 5 else 1
            f.lines.append(f'<path d="M{X[a]},{yy - 12} h{26 * side} v18 h{-22 * side}" fill="none" stroke="{c}" stroke-width="2" marker-end="url(#{mk})"/>')
            f.tags.append(f.text(X[a] + 36 * side, yy + 2, s, 12.5, INK, 700, "start" if side > 0 else "end", True)); continue
        g = 3 if b > a else -3
        f.lines.append(f'<path d="M{X[a]},{yy} H{X[b] - g}" fill="none" stroke="{c}" stroke-width="2"{d} marker-end="url(#{mk})"/>')
        f.tags.append(f.text((X[a] + X[b]) / 2, yy - 7, s, 12.5, INK, 700, "middle", True))
    f.h = int(y + 6); f.save()


def speed():
    f = Fig("speed-contribution", "パッチ適用の時間を、どのレイヤーがどこで縮めるか", 1500, 640)
    cols = [("気づく", "T0' 〜 T1"), ("適用前の準備", "影響確認、判断、日程の調整"), ("作り直して確かめる", "T1 〜 T3"), ("切り替える", "T3 〜 T5"), ("間に合わない間を守る", "T5 までの危険")]
    rows = [(OPS, "#f7f5ff", ["1 時間ごとに回し、\n適用日を待たない", "受け入れ条件を先に決め、\n1 件ずつ調べない", "", "人の確認を、コアの\nメジャー更新などに絞る", "緊急とみなす条件と縮退を\n先に合意しておく"]),
            (MNG, "#f3f9ff", ["悪用の一覧と台帳を\n5 分ごとに照合する", "対象のコンポーネントを\n1 分以内に特定する", "", "版ごとの指標を渡し、\n機械で判定できる", "停止する対象を\n自動で指示する"]),
            (DEP, "#fff6fa", ["ベースイメージと部品の\n更新を自動で検知する", "影響は、自動のテストと\n新旧の比較で確かめる", "再ビルド、検査、テストを\n自動で続けて行う", "短いカナリアで進め、\n悪ければ自動で戻す", "1 分以内に止め、\n直してから再開する"]),
            (RUN, "#f4fbf6", ["", "適用する対象を減らし、\n日程の調整をなくす", "", "新旧を同時に動かし、\n時間帯を選ばない", "WAF と外向き通信の拒否で\n被害を抑える"]),
            (APP, "#fff8f2", ["", "同じ系列のまま直る\n部品を選ぶ", "ビルド、起動、テストを\n短く保つ", "新旧が混ざっても動き、\n順番を待たない", "止めた機能だけが\n代替表示になる"])]
    x0, cw, y0, rh = 178, 256, 92, 92
    for i, (a, b) in enumerate(cols):
        x = x0 + i * (cw + 6); c = INK if i < 4 else BAD
        w = cw - 14 if i < 4 else cw
        tip = f" L{x + cw},{52} L{x + w},{80}" if i < 4 else f" L{x + w},{80}"
        f.back.append(f'<path d="M{x},24 L{x + w},24{tip} L{x},80 z" fill="{"#f1f3f5" if i < 4 else "#fff5f5"}" stroke="{c}" stroke-width="1.6"/>')
        f.front.append(f.text(x + w / 2, 48, a, 15, c, 700)); f.front.append(f.text(x + w / 2, 68, b, 12, SUB))
    for r, (c, fill, cells) in enumerate(rows):
        y = y0 + r * (rh + 8)
        f.back.append(f'<rect x="20" y="{y}" width="{x0 + 5 * (cw + 6) - 26}" height="{rh}" rx="8" fill="{fill}" stroke="{c}" stroke-width="1.6"/>')
        f.front.append(f.text(98, y + rh / 2 + 6, NAMES[c], 16.5, c, 700))
        for i, s in enumerate(cells):
            if not s: continue
            x = x0 + i * (cw + 6)
            f.front.append(f'<rect x="{x + 4}" y="{y + 12}" width="{cw - 8}" height="{rh - 24}" rx="6" fill="#fff" stroke="{c}" stroke-width="1.2"/>')
            for k, l in enumerate(s.split("\n")):
                f.fit(l, 13.5, cw - 16, "表"); f.front.append(f.text(x + cw / 2, y + rh / 2 - 4 + k * 20, l, 13.5, INK, 700))
    f.front.append(f.text(20, 616, "時点の記号は「時間の記録」に合わせた。空欄は、そのレイヤーが主な手段を持たないことを示す。", 12.5, SUB, 400, "start"))
    f.save()


def uncovered():
    f = Fig("uncovered-operations", "修正版で直る変化と、移行が要る変化", 1280, 470)
    f.group(300, 36, 956, 150, "このアーキテクチャが受け持つ範囲", DEP, "#fff8fb"); f.group(300, 222, 956, 190, "別に運用を決める範囲", OPS, "#f9f8ff")
    f.card("vul", 140, 112, "bug", "脆弱性の公開", "修正版が出る", GRAY, 216); f.card("eol", 140, 318, "clock", "サポートの終了、\n廃止、期限切れ", "修正版が出ない", GRAY, 216, 88)
    f.card("upd", 470, 112, "build", "定期更新、緊急パッチ", "自動で進む", DEP, 236); f.card("ok", 1090, 112, "app", "直った版で稼働", "", RUN, 216)
    f.card("none", 470, 278, "warn", "「更新なし」に見える", "異常として現れない", BAD, 236); f.card("list", 470, 366, "ledger", "期限の一覧", "終了日、移行先、担当", OPS, 236)
    f.card("plan", 780, 366, "user", "移行を計画する", "人が決める", OPS, 200); f.card("mig", 1090, 340, "branch", "機能レーン、\n基盤の変更", "新しい系列へ移る", DEP, 216, 88)
    f.link("vul:r", "upd:l"); f.link("upd:r", "ok:l"); f.link("eol:r:-14", "none:l", color=BAD, via=[(290, 304), (290, 278)]); f.link("eol:r:14", "list:l", via=[(290, 332), (290, 366)])
    f.link("list:r", "plan:l"); f.link("plan:r", "mig:l:26"); f.link("mig:t", "upd:b:60", "また修正版が届く系列に戻る", via=[(1090, 206), (530, 206)], at=(800, 200), color=RUN)
    f.legend([(DEP, "デプロイ基盤が実行する"), (OPS, "人が決める"), (RUN, "正常な状態"), (BAD, "見逃しやすいところ")], 444); f.save()


if __name__ == "__main__":
    for fn in (operations, management, deployment, pipeline_identities, canary, canary_failure, scheduled_maintenance, reference, operations_flow, announced, precautionary, update_schedule, platform, runtime, delivery, patch, stop_trigger, matching, states, data_sync, rebuild, frontend, frontend_release, auth, speed, uncovered):
        fn()
