"""クラウド別の構成図を SVG で書き出す。使い方は ../README.md を参照。"""
import base64
import pathlib
import sys
from html import escape

ICONS = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(__file__).resolve().parent.parent
DATE = "2026-12-30"
W, H = 1700, 1330
FONT = "'Noto Sans JP','Hiragino Sans','Yu Gothic UI',Meiryo,sans-serif"

AZ = ICONS / "diagrams/resources/azure"
AWS = ICONS / "aws-icons/icons"
GCP = ICONS / "gcp-icons/dist/icons"
INK, SUB = "#1f2328", "#57606a"
OWN = "#e8590c"      # コア。自社でパッチを適用する
AUX = "#f08c00"      # 補助。自社でパッチを適用する
PATCH = "#c2255c"    # パッチを適用する経路
LAYER = {"オペレーション": "#5f3dc4", "管理基盤": "#1971c2", "デプロイ基盤": "#c2255c", "実行基盤": "#2b8a3e", "アプリ": "#e8590c"}


class Diagram:
    def __init__(self, title, accent):
        self.accent, self.title = accent, title
        self.boxes, self.lines, self.nodes, self.tags = [], [], [], []

    # --- 部品 ---
    def text(self, x, y, s, size=14, color=INK, weight=400, anchor="middle"):
        return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
                f'text-anchor="{anchor}">{escape(s)}</text>')

    def image(self, path, x, y, size):
        mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
        data = base64.b64encode(path.read_bytes()).decode()
        return f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="data:{mime};base64,{data}"/>'

    def group(self, x, y, w, h, label, stroke, fill="none", dash=None, icon=None, rx=4,
              color=None, sw=1.5, flush=False, end=False):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.boxes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="{sw}"{d}/>')
        tx = x + 12
        if icon:
            off = 0 if flush else 7
            self.boxes.append(self.image(icon, x + off, y + off, 28 if flush else 24))
            tx = x + 38
        if end:
            self.boxes.append(self.text(x + w - 14, y + 21, label, 14, color or stroke, 700, "end"))
        else:
            self.boxes.append(self.text(tx, y + 21, label, 14, color or stroke, 700, "start"))

    def node(self, x, y, icon, name, role="", size=50, extra="", above=False, rfs=11.5, nfs=12.5):
        """アイコンの下に、製品名と役割を置く。x, y はアイコンの中心。"""
        self.nodes.append(self.image(icon, x - size / 2, y - size / 2, size))
        yy = y - size / 2 - 8 if above else y + size / 2 + 16
        for line in name.split("\n"):
            self.nodes.append(self.text(x, yy, line, nfs, INK, 700)); yy += 15
        for line in [l for l in (role, extra) if l]:
            self.nodes.append(self.text(x, yy, line, rfs, SUB)); yy += 14

    def card(self, x, y, w, h, icon, name, role, fs=13.5, rfs=12, isize=30):
        """アイコンの右に、製品名と役割を置く（Google Cloud の書き方）。"""
        self.nodes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff" '
                          f'stroke="#dadce0" stroke-width="1.2"/>')
        pad = 5 if isize < 28 else 7
        tx = x + pad + isize + 5
        self.nodes.append(self.image(icon, x + pad, y + h / 2 - isize / 2, isize))
        self.nodes.append(self.text(tx, y + h / 2 - 3, name, fs, INK, 700, "start"))
        self.nodes.append(self.text(tx, y + h / 2 + 13, role, rfs, SUB, 400, "start"))

    def unit(self, x, y, w, h, icon, name, product, note, split, core, stack=False):
        """自社でパッチを適用するコンポーネント。コアか補助かと、新旧の版を示す。"""
        col = OWN if core else AUX
        if stack:
            for o in (8, 4):
                self.nodes.append(f'<rect x="{x + o}" y="{y - o}" width="{w}" height="{h}" rx="6" fill="#fff" '
                                  f'stroke="{col}" stroke-width="1.4"/>')
        self.nodes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff" '
                          f'stroke="{col}" stroke-width="2.4"/>')
        self.nodes.append(self.image(icon, x + 10, y + 7, 38))
        kind, kw = ("コア", 36) if core else ("補助", 36)
        self.nodes.append(f'<rect x="{x + 56}" y="{y + 7}" width="{kw}" height="19" rx="4" fill="{col}"/>')
        self.nodes.append(self.text(x + 56 + kw / 2, y + 21, kind, 12, "#fff", 700))
        tfs = 14 if w < 380 else 15
        self.nodes.append(self.text(x + 56 + kw + 7, y + 22, name, tfs, INK, 700, "start"))
        self.nodes.append(self.text(x + 56, y + 40, product, 11.5, SUB, 400, "start"))
        self.nodes.append(self.text(x + 12, y + h - 9, note, 11.5, SUB, 400, "start"))
        px, pw = x + w - 116, 51
        for i, (lab, val, fill, c) in enumerate((("旧版", split[0], "#f1f3f5", "#495057"),
                                                 ("新版", split[1], "#fff4e6", OWN))):
            bx = px + i * (pw + 5)
            self.nodes.append(f'<rect x="{bx}" y="{y + 7}" width="{pw}" height="35" rx="4" fill="{fill}" '
                              f'stroke="{c}" stroke-width="1"/>')
            self.nodes.append(self.text(bx + pw / 2, y + 21, lab, 11, c, 700))
            self.nodes.append(self.text(bx + pw / 2, y + 36, val, 11, c))

    def arrow(self, pts, num=None, label=None, at=None, patch=False, lpos=None, anchor="middle", head=True):
        col = PATCH if patch else self.accent
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        dash = ' stroke-dasharray="7 4"' if patch else ""
        mk = "p" if patch else "a"
        self.lines.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"{dash} '
                          f'stroke-linejoin="round"' + (f' marker-end="url(#{mk})"/>' if head else "/>"))
        if num:
            cx, cy = at
            self.tags.append(f'<circle cx="{cx}" cy="{cy}" r="11.5" fill="{col}" stroke="#fff" stroke-width="1.5"/>'
                             + self.text(cx, cy + 4.5, num, 12, "#fff", 700))
        if label:
            lx, ly = lpos
            self.tags.append(f'<text x="{lx}" y="{ly}" font-size="11.5" fill="{col}" font-weight="700" '
                             f'text-anchor="{anchor}" paint-order="stroke" stroke="#fff" stroke-width="4">'
                             f'{escape(label)}</text>')

    def synthetic(self, x, y):
        self.nodes.append(f'<rect x="{x-24}" y="{y-20}" width="48" height="36" rx="5" fill="#fff" stroke="{INK}" '
                          f'stroke-width="2"/><path d="M{x-14},{y-9} l8,7 l-8,7 M{x},{y+6} h12" fill="none" '
                          f'stroke="{INK}" stroke-width="2.4"/>')
        self.nodes.append(self.text(x, y + 36, "合成リクエスト", 13.5, INK, 700))
        self.nodes.append(self.text(x, y + 52, "件数の補い、再開前の確認", 12, SUB))

    def legend(self, y):
        cy = y + 21
        g = [f'<rect x="24" y="{y}" width="{W-48}" height="42" rx="6" fill="#fff" stroke="#d0d7de"/>']
        for x, col, lab in ((40, OWN, "コア"), (116, AUX, "補助（自社で適用。台帳・照合・停止・再開の制御も自社）")):
            g.append(f'<rect x="{x}" y="{cy-9}" width="26" height="18" rx="4" fill="#fff" stroke="{col}" stroke-width="2.4"/>')
            g.append(self.text(x + 34, cy + 5, lab, 12.5, INK, 400, "start"))
        x2 = 576
        g.append(f'<path d="M{x2},{cy} h40" stroke="{self.accent}" stroke-width="2" marker-end="url(#a)"/>')
        g.append(self.text(x2 + 52, cy + 5, "要求とデータの流れ（呼び出す側 → 呼び出される側）", 12.5, INK, 400, "start"))
        x3 = 980
        g.append(f'<path d="M{x3},{cy} h40" stroke="{PATCH}" stroke-width="2" stroke-dasharray="7 4" marker-end="url(#p)"/>')
        g.append(self.text(x3 + 52, cy + 5, "パッチを適用する経路", 12.5, INK, 400, "start"))
        g.append(self.text(W - 40, cy + 5, f"{DATE} 作成・実環境では未検証", 12.5, SUB, 400, "end"))
        return "".join(g)

    def save(self, name):
        mk = "".join(f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                     f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
                     for i, c in (("a", self.accent), ("p", PATCH)))
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
               f'font-family="{FONT}"><title>{escape(self.title)}</title><defs>{mk}</defs>'
               f'<rect width="{W}" height="{H}" fill="#fff"/>'
               + self.text(24, 40, self.title, 22, INK, 700, "start")
               + "".join(self.boxes) + "".join(self.lines) + "".join(self.nodes) + "".join(self.tags)
               + self.legend(H - 56) + "</svg>")
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")


def edge_control(d, icon, product, x, waf_x, waf_y, rail):
    """エッジの制御。WAF を、用意した設定へ切り替える。"""
    y = 760
    d.boxes.append(f'<rect x="{x - 66}" y="{y - 34}" width="132" height="96" rx="6" fill="#fff" stroke="{OWN}" stroke-width="2"/>')
    d.node(x, y - 6, icon, "エッジの制御", product, size=40, nfs=11.5, rfs=9.5)
    layer_tag(d, x - 48, y - 62, "デプロイ基盤")
    d.arrow([(x + 66, y), (rail, y), (rail, waf_y), (waf_x, waf_y)], "F", at=(rail, y - 90), patch=True)


R0, R1, R2, R3, R4, R5 = 370, 456, 542, 628, 714, 800  # コンポーネント行の中心
CH = 72                                                 # 枠の高さ
SANDBOX_Y = 946                                         # サンドボックス行の中心
GH = ICONS / "diagrams/resources/onprem/ci/github-actions.png"
AUX_SPLIT, CORE_SPLIT = ("75%", "25%"), ("95%", "5%")
COMMON_XS = (484, 612, 740, 868, 996, 1124, 1252, 1380)  # 8 スロット
COMMON_SY = 1118


def layer_tag(d, x, y, name, anchor="start"):
    """レイヤーの名前を、色を付けた札で示す。"""
    tw = 13 * len(name) + 18
    x0 = x if anchor == "start" else x - tw
    d.tags.append(f'<rect x="{x0}" y="{y}" width="{tw}" height="21" rx="10.5" fill="{LAYER[name]}"/>'
                  + d.text(x0 + tw / 2, y + 15, name, 12, "#fff", 700))


def layer_strip(d, mng, own=((688, 1084, 104, 92), (816, 1084, 104, 92))):
    """共通のサービスの帯。左からデプロイ基盤、管理基盤、実行基盤。mng は管理基盤に置く製品の数。"""
    split = 804 + 128 * mng
    for x0, x1, name in ((426, 802, "デプロイ基盤"), (806, split - 2, "管理基盤"), (split + 2, 1444, "実行基盤")):
        d.boxes.append(f'<rect x="{x0}" y="1050" width="{x1 - x0}" height="132" rx="6" fill="#fff" '
                       f'stroke="{LAYER[name]}" stroke-width="1.6"/>')
    layer_tag(d, 506, 1056, "デプロイ基盤")
    layer_tag(d, 816, 1056, "管理基盤")
    layer_tag(d, split + 12, 1056, "実行基盤")
    for x, y, w, h in own:
        d.boxes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff" stroke="{OWN}" stroke-width="2"/>')
    layer_tag(d, 31, COMMON_SY - 62, "デプロイ基盤")


def common(d, user_icon, env_x, reg_x, orch_x, mon_x, strip_y, reg_stop_dx=34, box_top=1080, box_bottom=1178):
    """利用者、合成リクエスト、CI・オーケストレーター・照合のパッチ経路。"""
    d.node(82, 235, user_icon, "利用者", size=50)
    d.synthetic(82, 385)
    d.node(82, strip_y, GH, "GitHub Actions", "OIDC 分離", size=48, extra="build / deploy", rfs=11, nfs=12.5)
    # A: GH -> Registry
    d.arrow([(112, strip_y - 10), (reg_x - reg_stop_dx, strip_y - 10)], "A", at=(256, strip_y - 10), patch=True,
            label="再ビルドしたイメージを保管", lpos=(290, strip_y - 23))
    # GH -> Orchestrator（検証済みダイジェストで起動。下側レール 1）
    rail1 = 1210
    d.arrow([(82, strip_y + 76), (82, rail1), (orch_x, rail1), (orch_x, box_bottom)], patch=True,
            label="検証済みダイジェストで起動", lpos=(346, rail1 - 7))
    # B: Registry -> 環境
    d.arrow([(reg_x, box_top), (reg_x, 1012)], "B", at=(reg_x, 1034), patch=True,
            label="イメージを取得", lpos=(reg_x + 14, 1038), anchor="start")
    # C: Orchestrator -> 環境（CI 外で配分変更・待機）
    d.arrow([(orch_x, box_top), (orch_x, 1020), (env_x, 1020), (env_x, 714)], "C", at=(orch_x, 1038), patch=True,
            label="配分を変更", lpos=(orch_x + 12, 1038), anchor="start")
    # E: 台帳・照合 -> 停止・再開の制御 -> 環境
    if box_top == 1080:
        d.arrow([(815, 1106), (794, 1106)], patch=True)
    else:
        d.arrow([(868, 1158), (868, 1170), (740, 1170), (740, 1160)], patch=True)
    d.arrow([(740, box_top), (740, 1012)], "E", at=(740, 1034), patch=True,
            label="停止・つなぎ替え", lpos=(756, 1038), anchor="start")
    # D: Orchestrator -> 監視（下側レール 2）
    rail2 = 1254
    d.arrow([(orch_x + 14, box_bottom), (orch_x + 14, rail2), (mon_x, rail2), (mon_x, box_bottom)], "D",
            at=(840, rail2), patch=True, label="新旧の指標を比較（CI 外）", lpos=(860, rail2 + 14), anchor="start")


def units(d, x, w, icon, names, read_x, drop, left, notes, worker_icon=None):
    """6 つのコンポーネントとサンドボックス。読み取り（R2→R1）と投稿（R2→サンドボックス）を描く。"""
    top = lambda r: r - CH / 2
    d.unit(x, top(R0), w, CH, icon, "認証プロキシ", names[0], notes[0], CORE_SPLIT, True)
    d.unit(x, top(R1), w, CH, icon, "注文履歴", names[0], notes[1], AUX_SPLIT, False)
    d.unit(x, top(R2), w, CH, icon, "おすすめ、レビューなど" if w > 380 else "レビューなど", names[0], notes[2], AUX_SPLIT, False, stack=True)
    d.unit(x, top(R3), w, CH, icon, "注文の受付", names[0], notes[3], CORE_SPLIT, True)
    d.unit(x, top(R4), w, CH, worker_icon or icon, "注文のワーカー", names[1], notes[4], ("複数台", "1 台"), True)
    d.unit(x, top(R5), w, CH, worker_icon or icon, "リレー・投影ワーカー" if w > 380 else "リレー・投影", names[1], notes[5], ("複数台", "1 台"), False)
    d.unit(x, top(SANDBOX_Y), w, CH, icon, "サンドボックス", names[2], notes[6], AUX_SPLIT, False)
    e = x + w + 2
    # 補助（R2）の読み取りは R1 の線へ合流
    d.arrow([(e + 8, R2 - 10), (read_x, R2 - 10), (read_x, R1)], head=False)
    # 8: レビュー投稿 -> サンドボックス（アプリ用とサンドボックス用の隙間 y=862 を通す）
    n8_x = left + 56
    d.arrow([(x - 2, R2 + 22), (left, R2 + 22), (left, 862), (drop, 862), (drop, top(SANDBOX_Y) - 2)], "8", at=(n8_x, 862),
            label="投稿はキュー・ワーカー経由", lpos=(n8_x + 18, 871), anchor="start")
    return e


def azure():
    d = Diagram("Azure 構成図：脆弱性の修正版を適用し続けるワークロード", "#0078d4")
    a, sy = "#0078d4", COMMON_SY
    d.group(170, 90, 200, 560, "グローバル", "#8a8886", "#faf9f8")
    d.group(400, 90, 1070, 1138, "リージョン（可用性ゾーンに分散）", "#605e5c", "#fbfbfd", "6 4")
    d.group(430, 260, 770, 750, "仮想ネットワーク", a, "#f3f9fe", icon=AZ / "networking/virtual-networks.png")
    sub = dict(stroke="#0063b1", fill="#e5f1fb", dash="5 4")
    d.group(450, 292, 466, 558, "アプリ用サブネット（Container Apps 環境）", icon=AZ / "other/container-apps-environments.png", **sub)
    d.group(972, 292, 208, 558, "プライベートエンドポイント", icon=AZ / "networking/subnet.png", **sub)
    d.group(450, 874, 466, 120, "サンドボックス用（別の Container Apps 環境）", icon=AZ / "networking/network-security-groups.png", **sub)
    d.group(972, 874, 208, 120, "ファイアウォール用サブネット", icon=AZ / "networking/subnet.png", **sub)
    d.group(420, 1044, 1030, 144, "", "#605e5c", "#fff")
    d.boxes.append(d.text(1442, 1206, "共通のサービス（マネージド ID で接続）", 12.5, SUB, 700, "end"))

    layer_strip(d, 3)
    layer_tag(d, 1460, 97, "実行基盤", "end"); layer_tag(d, 360, 97, "実行基盤", "end"); layer_tag(d, 908, 297, "アプリ", "end")
    d.node(270, 235, AZ / "networking/front-door-and-cdn-profiles.png", "Front Door Premium", "エッジ・振り分け")
    d.node(270, 385, AZ / "networking/web-application-firewall-policieswaf.png", "WAF ポリシー", "マネージド規則と独自規則")
    d.node(270, 545, AZ / "newicons/external-id.png", "Entra External ID", "利用者の認証")
    d.node(690, 160, AZ / "storage/storage-accounts.png", "Storage（静的サイト）", "ページの骨組み・代替表示")

    e = units(d, 474, 416, AZ / "compute/container-apps.png",
              ("Container Apps", "Container Apps（受信なし）", "Container Apps（内部のみ）"), 900, 840, 462,
              ("PKCE・HttpOnly Cookie・短命 JWT",
               "読み取りモデルから返す・停止中は代替表示",
               "独立して動く・投稿はキュー経由",
               "依存を絞る・キューに入れるだけ",
               "業務とアウトボックスを同一更新",
               "ドメイン別リレー（コア／補助）・べき等投影",
               "投稿画像を処理・外向きは基盤に要る宛先だけ"),
              AZ / "other/worker-container-app.png")
    pe = AZ / "other/private-endpoints.png"
    for y in (R1, R3, R4):
        d.node(1076, y - 4, pe, "", size=44)
    d.node(1076, SANDBOX_Y - 8, AZ / "networking/firewalls.png", "Azure Firewall", "宛先の許可リスト", size=36)
    d.node(1330, R1 - 4, AZ / "databases/azure-cosmos-db.png", "Cosmos DB", "読み取りモデル", size=46)
    d.node(1330, R3 - 10, AZ / "integration/azure-service-bus.png", "Service Bus Premium", "キュー・トピック", size=46)
    d.node(1330, R4 + 8, AZ / "databases/azure-database-postgresql-server.png", "Database for PostgreSQL",
           "書き込み用の DB・アウトボックス", size=44, extra="ゾーン冗長（主系・待機系）", rfs=11)
    d.node(1580, SANDBOX_Y, AWS / "resource/Internet.svg", "外部サービス", "許可した宛先だけ")

    for x, i, n, r in zip(COMMON_XS, [
        "containers/container-registries",
        "integration/logic-apps",
        "compute/container-apps",
        "compute/container-apps",
        "monitor/application-insights",
        "monitor/monitor",
        "security/key-vaults",
        "identity/managed-identities",
    ], [
        "Container Registry",
        "Logic Apps",
        "停止・再開の制御",
        "台帳・照合",
        "Application Insights",
        "Azure Monitor",
        "Key Vault",
        "マネージド ID",
    ], [
        "イメージ保管",
        "配信オーケストレーター",
        "ジョブ（案）",
        "自作（5 分ごと）",
        "版ごとの遅延",
        "件数・エラー率",
        "シークレット保管",
        "それぞれの権限",
    ]):
        d.node(x, sy, AZ / f"{i}.png", n, r, size=40, nfs=11.5, rfs=9.5)

    d.arrow([(112, 235), (240, 235)], "1", at=(172, 235))
    d.arrow([(112, 385), (150, 385), (150, 250), (240, 250)])
    d.arrow([(270, 356), (270, 304)], label="適用", lpos=(296, 335), head=False)
    d.arrow([(300, 222), (330, 222), (330, 160), (660, 160)], "2", at=(480, 160), label="Private Link", lpos=(560, 149))
    d.arrow([(300, 242), (415, 242), (415, R0), (472, R0)], "3", at=(415, 306), label="Private Link", lpos=(422, 236), anchor="start")
    for yr in (R0, R1, R2):
        d.arrow([(415, yr), (415, yr + 86), (472, yr + 86)])

    # 右側の経路（PE 左端 = 1054）
    d.arrow([(e, R1), (1052, R1)], "4", at=(1010, R1))
    d.arrow([(e, R3 - 14), (1052, R3 - 14)], "5", at=(1024, R3 - 14))
    d.arrow([(e, R4 - 14), (912, R4 - 14), (912, R3 + 12), (1052, R3 + 12)], "6", at=(988, R3 + 12), label="取り出す", lpos=(1016, R3 + 42))
    d.arrow([(e, R4), (1052, R4)], "7", at=(1010, R4), label="業務＋OB", lpos=(1012, R4 - 14))
    # 9: ワーカー -> Firewall -> 外部
    d.arrow([(e, R4 + 24), (924, R4 + 24), (924, SANDBOX_Y), (1050, SANDBOX_Y)], "9", at=(924, 862))
    d.arrow([(1102, SANDBOX_Y), (1546, SANDBOX_Y)])
    # 10: リレー・投影ワーカー -> OB 読取（R4+18）/ トピック（R3+28）/ 読み取りモデル更新（R1+18）
    d.arrow([(e, R5 - 16), (936, R5 - 16), (936, R4 + 18), (1052, R4 + 18)], head=False)
    d.arrow([(e, R5), (948, R5), (948, R3 + 28), (1052, R3 + 28)], head=False)
    d.arrow([(e, R5 + 16), (960, R5 + 16), (960, R1 + 18), (1052, R1 + 18)], "10", at=(960, R5 + 16),
            label="OB→配信→投影", lpos=(976, R5 + 20), anchor="start")
    d.tags.append(f'<text x="1010" y="{R1 + 33}" font-size="11.5" fill="{d.accent}" font-weight="700" text-anchor="middle" paint-order="stroke" stroke="#fff" stroke-width="4">投影更新</text>')
    for y, t in ((R1 - 4, R1 - 4), (R3 - 4, R3 - 10), (R4 - 4, R4 + 8)):
        d.arrow([(1100, y), (1230, y), (1230, t), (1298, t)] if y != t else [(1100, y), (1298, t)])
    common(d, AZ / "identity/users.png", 446, COMMON_XS[0], COMMON_XS[1], COMMON_XS[5], sy, reg_stop_dx=30)
    edge_control(d, AZ / "compute/container-apps.png", "ジョブ（案）", 270, 302, 392, 356)
    d.save("azure")


def aws():
    d = Diagram("AWS 構成図：脆弱性の修正版を適用し続けるワークロード", "#3b48cc")
    G = AWS / "architecture-group"; S = AWS / "architecture-service"; Q = AWS / "resource"
    sy = COMMON_SY
    d.group(160, 74, 1330, 1166, "AWS Cloud", "#232f3e", "#fff", icon=G / "AWSCloudlogo.svg", rx=0, flush=True)
    d.group(400, 90, 1070, 1138, "リージョン", "#00a4a6", "#fff", "6 4", icon=G / "Region.svg", rx=0, flush=True)
    d.group(430, 260, 770, 750, "VPC（2 つ以上のアベイラビリティーゾーンに分散）", "#8c4fff", "#fff",
            icon=G / "VirtualprivatecloudVPC.svg", rx=0, flush=True)
    sub = dict(stroke="#00a4a6", fill="#e6f6f7", icon=G / "Privatesubnet.svg", rx=0, flush=True, color="#007f81", sw=0)
    d.group(442, 292, 112, 558, "ALB 用", **sub)
    d.group(564, 292, 366, 558, "アプリ用プライベートサブネット（ECS）", **sub)
    d.group(994, 292, 192, 372, "VPC エンドポイント", "#8c4fff", "#f7f3ff", "5 4", rx=0)
    d.group(994, 672, 192, 178, "DB 用サブネット", **sub)
    d.group(564, 874, 366, 120, "サンドボックス用（外への経路なし）", **sub)
    d.group(994, 874, 106, 120, "検査用", **sub)
    d.group(1106, 874, 80, 120, "公開", "#7aa116", "#f2f6e8", icon=G / "Publicsubnet.svg", rx=0,
            flush=True, color="#5c7a10", sw=0)
    d.group(420, 1044, 1030, 144, "", "#545b64", "#fff", rx=0)
    d.boxes.append(d.text(1442, 1206, "共通のサービス（IAM ロールで接続）", 12.5, SUB, 700, "end"))

    layer_strip(d, 2)
    layer_tag(d, 1460, 97, "実行基盤", "end"); layer_tag(d, 245, 160, "実行基盤"); layer_tag(d, 922, 297, "アプリ", "end")
    d.node(280, 235, S / "AmazonCloudFront.svg", "CloudFront", "エッジ・振り分け")
    d.node(280, 385, S / "AWSWAF.svg", "AWS WAF", "マネージド規則と独自規則")
    d.node(690, 160, S / "AmazonSimpleStorageService.svg", "S3", "ページの骨組み・代替表示")
    d.node(498, 499, Q / "ElasticLoadBalancingApplicationLoadBalancer.svg", "内部 ALB", "新旧へ配分", size=44)

    e = units(d, 580, 336, S / "AWSFargate.svg", ("ECS / Fargate",) * 3, 924, 870, 572,
              ("PKCE・HttpOnly Cookie・短命 JWT",
               "読み取りモデルから返す・代替表示",
               "独立して動く・投稿はキュー経由",
               "依存を絞る・キューに入れるだけ",
               "業務とアウトボックスを同一更新",
               "ドメイン別リレー（コア／補助）・べき等投影",
               "投稿画像を処理・外向きは管理系 EP のみ"))
    ep = Q / "AmazonVPCEndpoints.svg"
    d.node(1090, R1 - 4, ep, "ゲートウェイ型", size=38, above=True, nfs=11.5)
    d.node(1090, R2 - 4, ep, "インターフェイス型", size=34, above=True, nfs=11)
    d.node(1090, R3 - 4, ep, "インターフェイス型", size=34, above=True, nfs=11)
    d.node(1090, R4 + 14, S / "AmazonAurora.svg", "Aurora PostgreSQL", "書き込み用の DB", size=36, extra="アウトボックス表を含む", rfs=10.5, nfs=11.5)
    d.node(1330, R1 - 12, S / "AmazonDynamoDB.svg", "DynamoDB", "読み取りモデル", size=44)
    d.node(1330, R2 - 8, S / "AmazonSimpleNotificationService.svg", "SNS", "イベント配信", size=40)
    d.node(1330, R3 + 6, S / "AmazonSimpleQueueService.svg", "SQS", "キュー", size=44)
    d.node(1047, SANDBOX_Y, S / "AWSNetworkFirewall.svg", "Network Firewall", "許可リスト", size=34, nfs=11, rfs=10.5)
    d.node(1146, SANDBOX_Y, Q / "AmazonVPCNATGateway.svg", "NAT", "ゲートウェイ", size=34, nfs=11, rfs=10)
    d.node(1204, SANDBOX_Y, Q / "AmazonVPCInternetGateway.svg", "", size=32)
    d.nodes.append(d.text(1224, SANDBOX_Y + 30, "インターネットゲートウェイ", 11.5, SUB, 400, "start"))
    d.node(1580, SANDBOX_Y, Q / "Internet.svg", "外部サービス", "許可した宛先だけ")

    for x, i, n, r in zip(COMMON_XS, [
        "AmazonElasticContainerRegistry",
        "AWSStepFunctions",
        "AWSFargate",
        "AWSFargate",
        "AmazonCloudWatch",
        "AWSSecretsManager",
        "AWSIdentityandAccessManagement",
        "AmazonCognito",
    ], [
        "ECR",
        "Step Functions",
        "停止・再開の制御",
        "台帳・照合",
        "CloudWatch",
        "Secrets Manager",
        "IAM ロール",
        "Cognito",
    ], [
        "イメージ保管",
        "配信オーケストレーター",
        "Fargate（案）",
        "自作（5 分ごと）",
        "版ごとの指標・アラート",
        "シークレット保管",
        "それぞれの権限",
        "利用者の認証",
    ]):
        d.node(x, sy, S / f"{i}.svg", n, r, size=40, nfs=11.5, rfs=9.5)

    d.arrow([(112, 235), (250, 235)], "1", at=(190, 235))
    d.arrow([(112, 385), (150, 385), (150, 250), (250, 250)])
    d.arrow([(280, 356), (280, 304)], label="適用", lpos=(306, 335), head=False)
    d.arrow([(308, 222), (340, 222), (340, 160), (662, 160)], "2", at=(480, 160), label="OAC", lpos=(560, 149))
    d.arrow([(308, 242), (415, 242), (415, 499), (472, 499)], "3", at=(415, 330), label="VPC オリジン", lpos=(422, 236), anchor="start")
    d.arrow([(524, 480), (552, 480), (552, R0), (578, R0)])
    d.arrow([(524, 492), (558, 492), (558, R1), (578, R1)])
    d.arrow([(524, 504), (558, 504), (558, R2), (578, R2)])
    d.arrow([(524, 516), (552, 516), (552, R3), (578, R3)])

    # 右側の経路（EP / Aurora 左端 = 1070）
    d.arrow([(e, R1), (1068, R1)], "4", at=(1030, R1))
    d.arrow([(e, R3 - 14), (1068, R3 - 14)], "5", at=(1038, R3 - 14))
    d.arrow([(e, R4 - 14), (938, R4 - 14), (938, R3 + 12), (1068, R3 + 12)], "6", at=(1008, R3 + 12), label="取り出す", lpos=(1034, R3 + 36))
    d.arrow([(e, R4 + 6), (1068, R4 + 6)], "7", at=(1030, R4 + 6), label="業務＋OB", lpos=(1028, R4 + 26))
    # 9: ワーカー -> Network Firewall -> NAT -> IGW -> 外部
    d.arrow([(e, R4 + 26), (950, R4 + 26), (950, SANDBOX_Y), (1026, SANDBOX_Y)], "9", at=(950, 862))
    d.arrow([(1066, SANDBOX_Y), (1126, SANDBOX_Y)])
    d.arrow([(1166, SANDBOX_Y), (1186, SANDBOX_Y)])
    d.arrow([(1222, SANDBOX_Y), (1546, SANDBOX_Y)])
    # 10: リレー・投影ワーカー -> OB 読取（R4+22）/ SNS 発行（R2+8）/ 投影更新（R1+18）
    d.arrow([(e, R5 - 16), (962, R5 - 16), (962, R4 + 22), (1068, R4 + 22)], head=False)
    d.arrow([(e, R5), (972, R5), (972, R2 + 8), (1068, R2 + 8)], head=False)
    d.arrow([(e, R5 + 16), (984, R5 + 16), (984, R1 + 18), (1068, R1 + 18)], "10", at=(984, R5 + 16),
            label="OB→配信→投影", lpos=(1000, R5 + 20), anchor="start")
    d.tags.append(f'<text x="1030" y="{R1 + 33}" font-size="11.5" fill="{d.accent}" font-weight="700" text-anchor="middle" paint-order="stroke" stroke="#fff" stroke-width="4">投影更新</text>')
    # EP -> DynamoDB / SNS / SQS と SNS -> SQS の配信
    d.arrow([(1112, R1 - 4), (1210, R1 - 4), (1210, R1 - 12), (1304, R1 - 12)])
    d.arrow([(1110, R2 - 4), (1210, R2 - 4), (1210, R2 - 8), (1304, R2 - 8)])
    d.arrow([(1110, R3 - 4), (1210, R3 - 4), (1210, R3 + 6), (1304, R3 + 6)])
    d.arrow([(1356, R2 - 8), (1418, R2 - 8), (1418, R3 + 6), (1356, R3 + 6)], label="配信", lpos=(1434, 586), anchor="middle")
    common(d, Q / "Users.svg", 562, COMMON_XS[0], COMMON_XS[1], COMMON_XS[4], sy, reg_stop_dx=30)
    edge_control(d, S / "AWSFargate.svg", "Fargate（案）", 280, 312, 392, 366)
    d.save("aws")


def gcp():
    d = Diagram("Google Cloud 構成図：脆弱性の修正版を適用し続けるワークロード", "#1a73e8")
    I = lambda n: GCP / f"{n}.svg"
    net, sec, dbs, ops, dev = (I("networking-512-color-rgb"), I("securityidentity-512-color"),
                               I("databases-512-color"), I("observability-512-color"), I("devops-512-color"))
    integ = I("integrationservices-512-color")
    sy = COMMON_SY
    d.group(160, 74, 1330, 1166, "Google Cloud", "#dadce0", "#f8f9fa", rx=8, color="#5f6368")
    d.group(172, 108, 216, 420, "グローバル", "#dadce0", "#fff", rx=8, color="#5f6368")
    d.group(400, 108, 1070, 1120, "リージョン（ゾーンに分散）", "#aecbfa", "#f4f8ff", rx=8, color="#1967d2")
    d.group(430, 260, 466, 750, "Cloud Run", "#aecbfa", "#e8f0fe", rx=8, color="#1967d2")
    d.group(964, 260, 232, 750, "VPC（Direct VPC egress）", "#a8dab5", "#e6f4ea", rx=8, color="#137333")
    d.group(420, 1044, 1030, 144, "", "#dadce0", "#fff", rx=8, color="#5f6368")
    d.boxes.append(d.text(1442, 1206, "共通のサービス（サービスアカウントで接続）", 12.5, SUB, 700, "end"))

    d.card(180, 202, 200, 62, net, "Load Balancing", "エッジ・振り分け")
    d.card(180, 342, 200, 62, sec, "Cloud Armor", "WAF の規則")
    d.card(180, 444, 200, 62, net, "Cloud CDN", "キャッシュ")
    d.card(650, 134, 220, 62, I("cloud-storage-512-color"), "Cloud Storage", "ページの骨組み・代替表示")

    e = units(d, 456, 404, I("cloudrun-512-color-rgb"),
              ("Cloud Run サービス", "Cloud Run ワーカープール（案）", "Cloud Run サービス（内部のみ）"), 874, 680, 442,
              ("PKCE・HttpOnly Cookie・短命 JWT",
               "読み取りモデルから返す・停止中は代替表示",
               "独立して動く・投稿はキュー経由",
               "依存を絞る・キューに入れるだけ",
               "業務とアウトボックスを同一更新",
               "ドメイン別リレー（コア／補助）・べき等投影",
               "投稿画像を処理・外向きを拒否"))
    for y, to in ((R1, "Google の API 用"), (R3, "Google の API 用"), (R4, "Cloud SQL 用")):
        d.card(980, y - 28, 202, 56, net, "Private Service Connect", to, 12, 11, 26)
    d.card(980, SANDBOX_Y - 30, 202, 60, sec, "Secure Web Proxy", "宛先の許可リスト", 12.5, 11, 26)
    d.nodes.append(d.text(1081, SANDBOX_Y + 48, "Cloud NGFW で他の経路を拒否", 11.5, SUB))
    d.card(1234, R1 - 28, 216, 56, dbs, "Firestore", "読み取りモデル", 13, 11.5, 28)
    d.card(1234, R3 - 28, 216, 56, integ, "Pub/Sub", "キュー・イベント配信", 13, 11.5, 28)
    d.card(1234, R4 - 28, 216, 56, I("cloudsql-512-color"), "Cloud SQL（HA 構成）", "書き込み用 DB・アウトボックス", 12, 10.0, 26)
    d.node(1580, SANDBOX_Y, AWS / "resource/Internet.svg", "外部サービス", "許可した宛先だけ")

    cw = 120
    layer_strip(d, 2, ())
    layer_tag(d, 1460, 115, "実行基盤", "end"); layer_tag(d, 380, 115, "実行基盤", "end"); layer_tag(d, 888, 266, "アプリ", "end")
    for x in (740, 868):
        d.nodes.append(f'<rect x="{x - 63}" y="1089" width="126" height="68" rx="8" fill="{OWN}"/>')
    for x, i, n, r in zip(COMMON_XS, [
        dev,
        integ,
        I("cloudrun-512-color-rgb"),
        I("cloudrun-512-color-rgb"),
        ops,
        sec,
        sec,
        sec,
    ], [
        "Artifact Registry",
        "Cloud Workflows",
        "停止・再開の制御",
        "台帳・照合",
        "Monitoring",
        "Secret Manager",
        "IAM",
        "Identity Platform",
    ], [
        "イメージ保管",
        "オーケストレーター",
        "Cloud Run（案）",
        "自作（5 分ごと）",
        "版ごとの指標・アラート",
        "シークレット保管",
        "それぞれの権限",
        "利用者の認証",
    ]):
        d.card(x - cw / 2, sy - 26, cw, 62, i, n, r, fs=9.5, rfs=8.0, isize=20)

    d.arrow([(112, 233), (178, 233)], "1", at=(143, 233))
    d.arrow([(112, 385), (128, 385), (128, 250), (178, 250)])
    d.arrow([(280, 342), (280, 264)], label="適用", lpos=(306, 308), head=False)
    d.arrow([(382, 222), (394, 222), (394, 165), (648, 165)], "2", at=(480, 165), label="バックエンドバケット", lpos=(566, 154))
    d.arrow([(382, 242), (415, 242), (415, R0), (454, R0)], "3", at=(415, 306), label="サーバーレス NEG", lpos=(422, 236), anchor="start")
    for yr in (R0, R1, R2):
        d.arrow([(415, yr), (415, yr + 86), (454, yr + 86)])

    # 右側の経路（PSC 左端 = 980）
    d.arrow([(e, R1), (978, R1)], "4", at=(950, R1))
    d.arrow([(e, R3 - 14), (978, R3 - 14)], "5", at=(960, R3 - 14))
    d.arrow([(e, R4 - 14), (886, R4 - 14), (886, R3 + 12), (978, R3 + 12)], "6", at=(942, R3 + 12), label="取り出す", lpos=(954, R3 + 42))
    d.arrow([(e, R4), (978, R4)], "7", at=(950, R4), label="業務＋OB", lpos=(948, R4 - 12))
    d.arrow([(e, R4 + 24), (898, R4 + 24), (898, SANDBOX_Y), (978, SANDBOX_Y)], "9", at=(898, 862))
    d.arrow([(1184, SANDBOX_Y), (1546, SANDBOX_Y)])
    # 10: リレー・投影ワーカー -> OB 読取（R4+18）/ Pub/Sub（R3+24）/ 投影更新（R1+18）
    d.arrow([(e, R5 - 16), (908, R5 - 16), (908, R4 + 18), (978, R4 + 18)], head=False)
    d.arrow([(e, R5), (918, R5), (918, R3 + 24), (978, R3 + 24)], head=False)
    d.arrow([(e, R5 + 16), (928, R5 + 16), (928, R1 + 18), (978, R1 + 18)], "10", at=(928, R5 + 16),
            label="OB→配信→投影", lpos=(936, R5 + 36), anchor="middle")
    d.tags.append(f'<text x="952" y="{R1 + 36}" font-size="11.5" fill="{d.accent}" font-weight="700" text-anchor="middle" paint-order="stroke" stroke="#fff" stroke-width="4">投影更新</text>')
    for y in (R1, R3, R4):
        d.arrow([(1184, y), (1232, y)])
    common(d, AWS / "resource/Users.svg", 428, COMMON_XS[0], COMMON_XS[1], COMMON_XS[4], sy,
           reg_stop_dx=62, box_top=1092, box_bottom=1158)
    edge_control(d, I("cloudrun-512-color-rgb"), "Cloud Run（案）", 280, 382, 373, 394)
    d.save("gcp")


def page():
    """ページの縮退。通常、補助を 1 つ停止したとき、すべて停止したとき。"""
    w, h = 1240, 640
    d = Diagram("ページの縮退", "#1f2328")
    st, sf = "#558b2f", "#f1f8e9"
    G, GF = "#adb5bd", "#f1f3f5"
    o = [f'<rect width="{w}" height="{h}" fill="#fff"/>']
    T = d.text

    def block(x, y, bw, bh, name, kind, body, state="open"):
        col, fill = {"static": (st, sf), "core": (OWN, "#fff4e6"), "aux": (AUX, "#fff9db")}[kind]
        if state == "closed":
            col, fill = G, GF
        dash = ' stroke-dasharray="6 4"' if state == "closed" else ""
        o.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="6" fill="{fill}" stroke="{col}" stroke-width="2"{dash}/>')
        o.append(T(x + 12, y + 23, name, 14.5, INK if state == "open" else "#868e96", 700, "start"))
        tag = "代替表示" if state == "closed" else {"static": "静的", "core": "コア", "aux": "補助"}[kind]
        tw = 14 + 12 * len(tag)
        o.append(f'<rect x="{x + bw - tw - 8}" y="{y + 8}" width="{tw}" height="20" rx="4" fill="{col}"/>')
        o.append(T(x + bw - tw / 2 - 8, y + 22.5, tag, 12, "#fff", 700))
        for i, l in enumerate(body.split("\n")):
            o.append(T(x + 12, y + 46 + i * 18, l, 12.5, SUB if state == "open" else "#868e96", 400, "start"))

    def window(x, title, sub, closed):
        o.append(T(x + 185, 36, title, 18, INK, 700)); o.append(T(x + 185, 58, sub, 13, SUB))
        o.append(f'<rect x="{x}" y="76" width="370" height="488" rx="10" fill="#fff" stroke="#8c959f" stroke-width="1.6"/>')
        o.append(f'<path d="M{x},104 h370" stroke="#d0d7de"/>')
        for i in range(3):
            o.append(f'<circle cx="{x + 18 + i * 16}" cy="90" r="4.5" fill="#ced4da"/>')
        s_ = lambda k: "closed" if k in closed else "open"
        block(x + 14, 116, 342, 56, "お知らせ", "static", "メンテナンスの予定など")
        block(x + 14, 182, 342, 76, "商品の情報", "static", "写真、説明、価格\n（定期的に書き出したもの）")
        block(x + 14, 268, 342, 96, "注文", "core", "数量　［ 1 ］\n［ 注文する ］　受け付けてから処理する")
        block(x + 14, 374, 166, 84, "注文履歴", "aux", "しばらくしてから\nご覧ください" if "hist" in closed else "12/20　配送済み\n12/27　準備中", s_("hist"))
        block(x + 190, 374, 166, 84, "おすすめ", "aux", "人気の商品\n（用意した内容）" if "rec" in closed else "あなたに合わせた\n商品", s_("rec"))
        block(x + 14, 468, 342, 84, "レビュー", "aux", "最後に書き出した内容\n投稿の欄は消す" if "rev" in closed else "新しい順に表示\n［ 投稿する ］　画像も付けられる", s_("rev"))

    window(24, "通常", "すべてのコンポーネントが動く", ())
    window(435, "おすすめに脆弱性が見つかった", "おすすめだけを止めて直す", ("rec",))
    window(846, "補助をすべて停止した", "静的な内容とコアは動き続ける", ("hist", "rec", "rev"))
    o.append(T(w / 2, 604, "停止した領域は、ページの骨組みが代替表示に切り替える。ほかの領域は動き続ける。", 14, INK, 400))
    (OUT / "page.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'font-family="{FONT}"><title>ページの縮退</title>' + "".join(o) + "</svg>", encoding="utf-8")


def timeline():
    """停止と再開の時間の流れ。横軸は対象を特定してからの分。"""
    w, h, x0, px = 1240, 560, 210, 64
    X = lambda m: x0 + m * px
    T = Diagram("", "#000").text
    o = [f'<rect width="{w}" height="{h}" fill="#fff"/>', T(24, 36, "コンポーネントを止めて直し、再開するまで", 19, INK, 700, "start")]
    for m in range(0, 16):
        o.append(f'<path d="M{X(m)},74 V486" stroke="#e9ecef" stroke-width="1"/>')
        o.append(T(X(m), 66, str(m), 12.5, SUB))
    o.append(T(X(15) + 14, 66, "分", 12.5, SUB, 400, "start"))
    lanes = ["利用者の画面", "旧版（脆弱性あり）", "新版", "本番用の経路", "テスト用の経路", "エッジの設定"]
    Y = lambda i: 88 + i * 66
    for i, n in enumerate(lanes):
        o.append(T(24, Y(i) + 28, n, 14.5, INK, 700, "start"))
        if i:
            o.append(f'<path d="M24,{Y(i) - 10} H{X(15) + 20}" stroke="#f1f3f5"/>')

    def bar(i, a, b, label, fill, stroke, color=INK, dash=False, size=13):
        d = ' stroke-dasharray="6 4"' if dash else ""
        o.append(f'<rect x="{X(a)}" y="{Y(i)}" width="{(b - a) * px}" height="44" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.8"{d}/>')
        lines = label.split("\n")
        for k, l in enumerate(lines):
            o.append(T(X(a) + (b - a) * px / 2, Y(i) + 27 - (len(lines) - 1) * 8 + k * 16, l, size, color, 700 if len(lines) == 1 else 400))

    ok, okf, gr, grf = "#2b8a3e", "#ebfbee", "#adb5bd", "#f1f3f5"
    bar(0, 0, 1, "通常", okf, ok); bar(0, 1, 10, "代替表示（ほかの領域は動き続ける）", grf, gr, "#495057", True); bar(0, 10, 15, "通常", okf, ok)
    bar(1, 0, 1, "稼働", "#fff5f5", "#c92a2a", "#c92a2a"); bar(1, 1, 15, "停止。脆弱性のあるコードは動かない", grf, gr, "#495057", True)
    bar(2, 0, 3, "再ビルド", "#fff4e6", OWN); bar(2, 3, 6, "検査、テスト", "#fff4e6", OWN); bar(2, 6, 7, "起動", "#fff4e6", OWN)
    bar(2, 7, 10, "確認と切り替え", "#fff4e6", OWN); bar(2, 10, 15, "公開。5 分間は見守る", okf, ok)
    bar(3, 0, 1, "旧版へ", "#fff5f5", "#c92a2a", "#c92a2a"); bar(3, 1, 10, "つながる先がなく、失敗を返す", grf, gr, "#495057", True); bar(3, 10, 15, "新版へ", okf, ok)
    bar(4, 7, 9, "合成リクエスト\n300 件", "#e7f5ff", "#1971c2", "#1971c2", size=12.5)
    bar(5, 0, 15, "はじめから終わりまで変えない", "#fff", "#ced4da", SUB)
    for m, l in ((0, "対象を特定"), (1, "停止"), (10, "再開")):
        o.append(f'<path d="M{X(m)},74 V496" stroke="{PATCH}" stroke-width="2"/>')
        o.append(T(X(m), 514, l, 13.5, PATCH, 700))
    o.append(T(24, 544, "時間は仮定からの計算で、検証で確かめる。確認できなければ、停止したままにして直す。", 12.5, SUB, 400, "start"))
    (OUT / "stop-and-resume.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'font-family="{FONT}"><title>停止と再開の時間の流れ</title>' + "".join(o) + "</svg>", encoding="utf-8")


def layers():
    """5 つのレイヤーと、レイヤーのあいだの指示と情報の流れ。"""
    w, h, x0, bw = 1240, 800, 24, 850
    T = Diagram("", "#000").text
    o = [f'<rect width="{w}" height="{h}" fill="#fff"/>']
    bands = [
        ("オペレーション", "いつ、だれが、何を判断して動かすかを決める",
         ["更新の間隔", "緊急とみなす条件", "縮退の段階", "当番", "訓練", "時間の目標"], "#f3f0ff"),
        ("管理基盤", "脆弱性や異常を見つけて知らせる",
         ["台帳（SBOM）", "照合", "観測", "外形監視", "スキャン"], "#e7f5ff"),
        ("デプロイ基盤", "版を安全に置き換え、必要なときに止める",
         ["パイプライン", "レジストリ", "配信オーケスト\nレーター", "配信制御", "停止・再開の\n制御", "エッジの制御"], "#fff0f6"),
        ("実行基盤", "アプリを動かし、攻撃と被害の広がりを抑える",
         ["エッジ（WAF）", "コンテナ", "ネットワーク", "権限", "DB・キュー"], "#ebfbee"),
        ("アプリ", "置き換えや停止に耐える条件を満たす",
         ["コア コンポーネント", "補助コンポーネント", "画面側のコード"], "#fff4e6")]
    H_, GAP = 122, 32
    Y = lambda i: 24 + i * (H_ + GAP)
    for i, (n, role, parts, fill) in enumerate(bands):
        c, y = LAYER[n], Y(i)
        o.append(f'<rect x="{x0}" y="{y}" width="{bw}" height="{H_}" rx="8" fill="{fill}" stroke="{c}" stroke-width="2"/>')
        o.append(T(x0 + 18, y + 33, n, 19, c, 700, "start"))
        o.append(T(x0 + 178, y + 32, role, 14.5, INK, 400, "start"))
        pw = (bw - 36 - 10 * (len(parts) - 1)) / len(parts)
        for k, p in enumerate(parts):
            px = x0 + 18 + k * (pw + 10)
            o.append(f'<rect x="{px}" y="{y + 54}" width="{pw}" height="48" rx="5" fill="#fff" stroke="{c}" stroke-width="1.2"/>')
            ls = p.split("\n")
            for q, s in enumerate(ls):
                o.append(T(px + pw / 2, y + 83 + (q - (len(ls) - 1) / 2) * 17, s, 14 if len(s) < 11 else 12.5, INK, 700))
    xr = x0 + bw

    def down(i, x, label, c):
        o.append(f'<path d="M{x},{Y(i) + H_} V{Y(i + 1) - 3}" stroke="{c}" stroke-width="2.4" marker-end="url(#m{i})"/>')
        o.append(f'<defs><marker id="m{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
                 f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker></defs>')
        o.append(T(x + 14, Y(i) + H_ + 21, label, 13.5, c, 700, "start"))

    def side(a, b, x, label, c, key, ya=0, yb=0):
        y1, y2 = Y(a) + H_ / 2 + ya, Y(b) + H_ / 2 + yb
        o.append(f'<defs><marker id="s{key}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
                 f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker></defs>')
        o.append(f'<path d="M{xr},{y1} H{x} V{y2} H{xr + 4}" fill="none" stroke="{c}" stroke-width="2.4" marker-end="url(#s{key})"/>')
        for k, l in enumerate(label.split("\n")):
            o.append(T(x + 12, (y1 + y2) / 2 - 3 + k * 19, l, 13.5, c, 700, "start"))

    down(0, 200, "判定に使う条件を渡す", LAYER["オペレーション"])
    down(1, 200, "停止、緊急パッチ、WAF の強化を指示する", LAYER["管理基盤"])
    down(2, 200, "版を置き換える、止める。WAF の設定を切り替える", LAYER["デプロイ基盤"])
    down(3, 200, "置き換えと停止に耐えることを求める", LAYER["実行基盤"])
    side(1, 0, 920, "人に知らせる\n人を呼ぶ", LAYER["管理基盤"], "a", -20, 24)
    side(0, 2, 1060, "更新の間隔を決める\nコアの停止を承認する", LAYER["オペレーション"], "b", -8, -24)
    side(3, 1, 920, "稼働中の版、指標\n拒否した通信", LAYER["実行基盤"], "c", 0, 24)
    (OUT / "layers.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'font-family="{FONT}"><title>5 つのレイヤー</title>' + "".join(o) + "</svg>", encoding="utf-8")


azure(); aws(); gcp(); page(); timeline(); layers()
