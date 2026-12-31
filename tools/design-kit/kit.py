#!/usr/bin/env python3
"""ヒアリングの答えから、構成案と設定ファイルを組み立てる。外部のパッケージは要らない。

  kit.py questions [answers.yaml] [--limit 5]   まだ答えのない質問を、理由と選択肢つきで出す
  kit.py check answers.yaml                      答えの形と、矛盾を確かめる
  kit.py propose answers.yaml --out <フォルダー>  構成案（proposal.md）、構成図、設定ファイルを書き出す

決まりに従って決められることだけを行う。事情を聞くことと、案を説明することは、人か AI が行う。
"""
import argparse
import json
import pathlib
import re
import shutil
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/conformance-check"))
sys.path.insert(0, str(HERE))
from conformance_check.yaml_lite import YamlParseError, load_yaml_file  # noqa: E402

import diagram  # noqa: E402

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,50}")
USE = re.compile(r"(db|queue|cache|blob|external):([a-z0-9-]+)(?::(read|write|readwrite|send|receive))?")
BANK = load_yaml_file(HERE / "questions.yaml")
UNKNOWN = (None, "", "unknown", "undecided")
# 新旧の版を同時に動かせない理由と、取り除き方
REASONS = {
    "session": ("サインインの状態をアプリが持つ", "状態を DB か共有の保存先に移す。移すまでは 1 台で動かすため、その 1 台が止まると使えなくなる"),
    "startup_migration": ("起動するときに DB の形を変える", "DB の変更を起動から切り離し、機能の変更として前もって流す。切り離すまでは、起動だけで DB の形が変わるので、修正版の自動適用を始めない（I-02、I-05）"),
    "singleton": ("同時に 1 つしか動けない処理がある", "その処理を、別の部分に分けるか、排他の仕組みを入れる。それまでは 1 台で動かす"),
    "ui_coupling": ("画面とサーバーを同時に替える必要がある", "古い画面から新しいサーバーを呼んでも動くように、API の互換性を 1 つ前の版まで保つ"),
}
SHOWN = {"True": "はい", "False": "いいえ", "true": "はい", "false": "いいえ", "main_stops": "主な目的を果たせない（コア）", "public": "届く", "confidential": "個人情報などを含む", "most": "ほとんど", "no": "ない", "none": "いない"}


def clock(text):
    """時刻を HH:MM の形にそろえる。時刻として読めなければ None。"""
    m = re.fullmatch(r"([01]?[0-9]|2[0-3]):([0-5][0-9])", str(text).strip())
    return f"{int(m[1]):02d}:{m[2]}" if m else None


def get(data, path):
    for key in path.split("."):
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def questions(answers):
    """まだ答えのない質問。必須のものを先に出す。"""
    out = []
    for q in BANK["questions"]:
        value = get(answers, q["id"])
        if value is None or (value == [] and q.get("required")):
            out.append(q)
    for c in answers.get("components") or []:
        for q in BANK["component_questions"]:
            if q["id"] not in c:
                out.append({**q, "id": f"components[{c.get('name', '?')}].{q['id']}"})
    return sorted(out, key=lambda q: (not q.get("required", False), not q.get("decides", False)))


def problems(answers):
    """構成案を作れない理由。"""
    out = [f"{q['id']}: 答えがない（{q['ask']}）" for q in questions(answers) if q.get("required")]
    for q in BANK["questions"]:
        v = get(answers, q["id"])
        if v is None or v == "unknown":
            if v and q["type"] in ("name", "components"):
                out.append(f"{q['id']}: 分からないままでは進められない")
            continue
        if q["type"] == "choice" and str(v) not in q["options"]:
            out.append(f"{q['id']}: {v} は選べない。{', '.join(q['options'])} から選ぶ")
        if q["type"] == "bool" and not isinstance(v, bool):
            out.append(f"{q['id']}: true か false で答える")
        if q["type"] == "name" and not NAME.fullmatch(str(v)):
            out.append(f"{q['id']}: 英小文字、数字、ハイフンで書く")
    seen = set()
    for c in answers.get("components") or []:
        name = str(c.get("name", ""))
        if not NAME.fullmatch(name) or name in seen:
            out.append(f"components: 名前「{name}」が正しくないか、重なっている")
        seen.add(name)
        for q in BANK["component_questions"]:
            v = c.get(q["id"])
            if v not in (None, "unknown") and "options" in q and str(v) not in q["options"]:
                out.append(f"components[{name}].{q['id']}: {v} は選べない。{', '.join(q['options'])} から選ぶ")
        for r in c.get("overlap_reasons") or []:
            if r not in REASONS:
                out.append(f"components[{name}].overlap_reasons: {r} は選べない。{', '.join(REASONS)} から選ぶ")
        if c.get("overlap_reasons") and str(c.get("overlap")) == "yes":
            out.append(f"components[{name}]: 同時に動かせる（overlap: yes）のに、動かせない理由が書かれている")
        for x in c.get("paths") or []:
            if not str(x).startswith("/"):
                out.append(f"components[{name}].paths: 「{x}」は / から始める")
        for u in c.get("uses") or []:
            if not USE.fullmatch(str(u)):
                out.append(f"components[{name}].uses: 「{u}」の形が正しくない。例: db:orders:readwrite")
    if seen and not any(c.get("stop_impact") in ("main_stops", "unknown") for c in answers.get("components") or []):
        out.append("components: コアになるもの（stop_impact: main_stops）が 1 つもない。主な目的を担う部分を確かめる")
    return out


class Plan:
    """答えから決めたこと。どの決定にも理由を付け、確かめていないことを別に残す。"""

    def __init__(self, answers):
        self.a, self.assumed, self.gaps, self.added = answers, [], [], []
        for q in BANK["questions"]:
            if get(answers, q["id"]) in UNKNOWN and q["type"] not in ("name", "components"):
                used = self.value(q["id"])
                self.assumed.append((q["label"], "" if used in UNKNOWN else SHOWN.get(str(used), str(used))))
        self.components = [self.component(c) for c in answers["components"]]
        if len(self.components) == 1 and self.value("usage.has_ui") and self.value("usage.ui_rendering") != "static" and not self.components[0]["paths"]:
            self.components[0]["paths"] = ["/*"]
        self.guessed = [c["name"] for c, a in zip(self.components, answers["components"]) if c["exposure"] == "public" and not a.get("paths")]
        self.support()
        # カナリアで置き換えるコア。カナリアで外れた緊急の修正版は、承認があれば止めて適用する（ADR-0064）
        self.stoppable = [c["name"] for c in self.components if c["tier"] == "core" and c["overlap"] == "yes"]
        # 新旧の版を同時に動かせないコア。実際の悪用が確認されたときは、承認があれば止めて適用する（ADR-0069）
        self.fixed = [c["name"] for c in self.components if c["tier"] == "core" and c["overlap"] != "yes"]
        if not self.stoppable and not self.fixed:  # 承認の対象になるコアがなければ、聞いても使わない
            label = next(q["label"] for q in BANK["questions"] if q["id"] == "org.core_stop_when_exploited")
            self.assumed = [x for x in self.assumed if x[0] != label]
        self.features = self.flags()
        self.profile, self.profile_why = self.choose_profile()
        self.find_gaps()

    def value(self, path, default=None):
        """答え。なければ default、分からなければ安全側の値を使う。"""
        v = get(self.a, path)
        if v is None or v == "unknown":
            q = next(q for q in BANK["questions"] if q["id"] == path)
            v = q.get("safe", q.get("default", default)) if v == "unknown" else q.get("default", q.get("safe", default))
        return v

    def component(self, c):
        c = dict(c)
        for q in BANK["component_questions"]:
            if c.get(q["id"]) == "unknown" and "safe" in q:
                c[q["id"]] = q["safe"]
                self.assumed.append((f"{c['name']} の「{q['label']}」", SHOWN[q["safe"]]))
        core = c["stop_impact"] == "main_stops"
        overlap = str(c.get("overlap", "unknown"))
        if overlap == "unknown":
            self.assumed.append((f"{c['name']} の新旧の版を、同時に動かせるか", "動かせない"))
        if overlap == "yes":
            normal, emergency = ("標準のカナリア", "短いカナリア") if core else ("短いカナリア", "止めて直す")
        elif core:
            normal, emergency = "メンテナンス時間に適用", "承認を得て、臨時のメンテナンス時間に適用"
        else:
            normal, emergency = "止めて直す（数分の代替表示）", "止めて直す"
        return {**c, "tier": "core" if core else "aux", "overlap": overlap, "role": c.get("role", "api"), "language": c.get("language", "unknown"), "uses": [str(u) for u in c.get("uses") or []],
                "fallback": c.get("fallback", "しばらく使えないと知らせる"), "normal": normal, "emergency": emergency, "reasons": c.get("overlap_reasons") or [], "paths": c.get("paths") or [],
                "replicas": 1 if {"session", "singleton"} & set(c.get("overlap_reasons") or []) else 2}

    def support(self):
        """答えから必要だと分かる部品を足す。"""
        roles = {c["role"] for c in self.components}
        base = {"exposure": "internal", "language": "unknown", "overlap": "yes", "uses": [], "long_connections": False, "reasons": [], "paths": [], "replicas": 2}
        if self.value("usage.parses_user_files") and "sandbox" not in roles:
            self.added.append(("file-sandbox", "利用者が作ったファイルの解析を、外部に出られない場所に分けるため（D-3）"))
            self.components.append({**base, "name": "file-sandbox", "purpose": "利用者のファイルを解析する。外部にも DB にもつながらない", "tier": "aux", "role": "sandbox", "fallback": "ファイルの受け付けを止める", "normal": "短いカナリア", "emergency": "止めて直す"})
        if self.value("usage.has_signin") and self.value("usage.has_ui") and self.value("usage.signin_by") != "app" and "auth" not in roles:
            self.added.append(("auth-proxy", "認証トークンを画面のコードから見えない所で受け渡すため（ADR-0048）"))
            self.components.append({**base, "name": "auth-proxy", "purpose": "サインインとトークンの受け渡し", "tier": "core", "role": "auth", "exposure": "public", "paths": ["/auth/*"], "uses": ["external:identity-provider"], "fallback": "新しいサインインを止める", "normal": "標準のカナリア", "emergency": "短いカナリア"})

    def kinds(self):
        return {USE.fullmatch(u)[1] for c in self.components for u in c["uses"]}

    def flags(self):
        workers = any(c["role"] == "worker" for c in self.components)
        return {
            "has_ui": bool(self.value("usage.has_ui")), "has_browser_signin": bool(self.value("usage.has_signin") and self.value("usage.has_ui")), "uses_static_storage": bool(self.value("usage.has_ui")) and self.value("usage.ui_rendering") == "static",
            "uses_static_export": any(c["role"] == "static-exporter" for c in self.components), "uses_async_writes": "queue" in self.kinds() and workers, "uses_read_models": any(c["role"] == "projection" for c in self.components),
            "parses_user_files": bool(self.value("usage.parses_user_files")), "uses_l3_degradation": False, "uses_private_registry": False,
        }

    def choose_profile(self):
        own = [c for c in self.components if c["name"] not in {n for n, _ in self.added}]
        if self.value("data.sensitivity") == "regulated":
            return "hardened", "法令や業界の基準の対象になるデータを扱う"
        if len(own) == 1:
            return "minimal", "機能を分けていないため、必須の項目を中心に始める"
        return "standard", "複数の部分に分かれており、一部だけを止めて残りを動かせる"

    def gap(self, ident, title, reason, lost, instead):
        self.gaps.append({"id": ident, "title": title, "reason": reason, "lost": lost, "instead": instead})

    def find_gaps(self):
        fixed = self.fixed
        if fixed:
            allowed = str(self.value("org.maintenance_allowed"))
            note = {"yes": "", "no": "短い停止も受け入れられないと答えているので、混在できない原因を先に取り除く。", "unknown": "短い停止を受け入れられるかは、確かめていない。"}[allowed]
            self.gap("B-4", "新旧の版を同時に動かせない", f"{'、'.join(fixed)} が、新旧の版を同時に動かせない（または確かめていない）", "止めずに置き換えられず、適用は次のメンテナンス時間まで待つ", f"前もって合意したメンテナンス時間に、掲示から再開までを自動で進める。{note}")
        if self.value("system.runs_in_containers") == "no":
            self.gap("containers", "コンテナで動かせない", "いまの作りでは、コンテナで動かせない部分がある", "この案の速さと、戻しやすさを得られない", "動かせる部分から移す。残りはこの案の外に置き、いまの方法での更新と、WAF での守りを続ける")
        for r in REASONS:
            who = [c["name"] for c in self.components if r in c["reasons"]]
            if who:
                self.gap(r.replace("_", "-"), REASONS[r][0], f"{'、'.join(who)} が、新旧の版を同時に動かせない原因になっている", "取り除くまで、止めて適用する", REASONS[r][1])
        if self.value("usage.signin_by") == "app" and self.value("usage.has_signin"):
            self.gap("signin-in-app", "サインインをアプリの中で行う", "外部の認証サービスを使っていない", "認証の部分だけを、分けて直せない", "いまの仕組みを残し、認証に関わる部品も台帳に載せて、同じ流れで適用する")
        if self.profile == "minimal":
            self.gap("component-split", "機能を分けていない", "1 つの部分だけで動いている", "脆弱性のある機能だけを止められない", "WAF の規則の強化と、全体への迅速な適用で補う")
        if self.value("data.immediate_consistency") == "most":
            self.gap("async-writes", "書き込みの即時の確定が要る", "ほとんどの操作で、結果がその場で確定している必要がある", "DB の切り替えの瞬断が、利用者に見える", "同期処理のままにし、DB を高可用性の構成にする。失敗は呼び出し側で再試行する")
        if str(self.value("tests.automated")) != "yes":
            self.gap("tests", "自動のテストが足りない", "主な操作を通すテストが、そろっていない", "影響確認の手間が残る", "主な操作のテストから用意する。そろうまでは、更新の候補を人が確かめる")
        if self.value("data.managed_services") is False:
            self.gap("A-1", "マネージドサービスを使えない", "DB やキューを自社で動かす", "自社で適用する対象が増える", "台帳に載せ、データの形が変わらない修正版だけを自動で適用する")
        long = [c["name"] for c in self.components if c.get("long_connections") is True]
        if long:
            self.gap("long-connections", "長時間の接続が中心である", f"{'、'.join(long)} が、つなぎっぱなしの接続を使う", "切り替えが終わるまでの時間が延びる", "新しい接続から新版へ移し、古い接続は上限の時間まで待つ")

    def open_items(self):
        """人が決めるか、確かめる必要があること。"""
        out = [f"{label}。" + (f"「{used}」として組み立てた" if used else "決まっていない") for label, used in self.assumed]
        rate = str(self.value("usage.requests_per_second"))
        if not re.fullmatch(r"[\d.]+", rate) or float(rate) < 20:
            out.append("リクエストが少ないか、分からない。新旧の版を比べるには 1 秒あたり 20 件ほど要るため、合成リクエストで補う（C-3）")
        if self.value("org.change_approval"):
            out.append("本番の変更に 1 件ごとの承認が要る。条件を満たす更新を、まとめて前もって承認する形にできるかを、承認する人と相談する")
        if self.stoppable and str(self.value("org.core_stop_when_exploited")) == "no":
            out.append(f"{'、'.join(self.stoppable)} を止める承認を、前もって取らないと答えている。悪用が確認された修正版がカナリアで 2 回外れると、人が応答するまで脆弱性が残る。この危険を受け入れるかを決める")
        if self.fixed and str(self.value("org.core_stop_when_exploited")) == "no":
            out.append(f"{'、'.join(self.fixed)} を止める承認を、前もって取らないと答えている。悪用が確認されても、人が応答しなければ、次のメンテナンス時間まで脆弱性が残る。この危険を受け入れるかを決める")
        if self.value("org.oncall") != "always":
            out.append("夜間や休日に応答できないときの動作（WAF の規則を自動で強め、翌営業日まで待つなど）と、そのあいだの危険を受け入れるかを決める")
        hour = str(self.value("usage.quiet_hour"))
        if hour not in ("unknown", "none") and not clock(hour):
            out.append(f"メンテナンス時間の時刻が決まっていない。候補は「{hour}」。何時に始めるかを決める")
        if self.guessed:
            out.append(f"{'、'.join(self.guessed)} の URL のパスは、仮の値である。`policy/permissions.yaml` の `inbound` を、実際のパスに直す")
        busy = str(self.value("usage.busy_times"))
        one = [c["name"] for c in self.components if c["replicas"] == 1]
        if one and busy != "none":
            out.append(f"{'、'.join(one)} は台数を増やせない。混み合う時間に 1 台で足りるかを測る。足りなければ、1 台でしか動かせない原因を取り除くことを最優先にする")
        if busy not in ("unknown", "none"):
            out.append(f"止めたくない時間帯（{busy}）を、コアの停止でも、補助の更新でも避ける。日で避けるなら `policy/maintenance.yaml` の `skip_dates` に、時間帯で避けるなら更新を始めるワークフローの条件に書く")
        out += [f"{c['name']} を同時に動かせない理由が分からない。理由によって、先に直すことと、動かす台数が変わる" for c in self.components if c["overlap"] == "no" and not c["reasons"]]
        out += [f"{c['name']} の DB の種類が分からない。マネージドサービスにあるかを確かめる" for c in self.components if any(u.startswith("db:") for u in c["uses"])][:1]
        if any(n == "file-sandbox" for n, _ in self.added):
            out.append("file-sandbox に、だれが、どうやってファイルを渡すかを決める。結果の受け取り方も決め、`policy/permissions.yaml` に書く")
        if self.value("usage.has_ui") and self.value("usage.ui_rendering") != "static":
            out.append("止めているあいだの案内を、エッジから返せるかを確かめる。画面をアプリが作るため、アプリと一緒に案内も消える")
        out += [f"{c['name']} の言語と版が分からない。サポートの期限と、署名のあるイメージがあるかを確かめる" for c in self.components if c["language"] == "unknown"]
        return out


# ---- 書き出し ----

def yaml_value(v):
    return json.dumps(v, ensure_ascii=False)


def manifest(p):
    cloud = p.value("system.cloud")
    out = ["# kit.py が、ヒアリングの答えから作った。準拠検証ツールの入力になる", "version: 1", "workload:", f"  name: {p.a['system']['name']}", f"  cloud: {'unspecified' if cloud == 'undecided' else cloud}", f"  iac: {p.value('system.iac')}", f"  profile: {p.profile}", "features:"]
    out += [f"  {k}: {str(v).lower()}" for k, v in p.features.items()]
    out.append("components:")
    data = {"regulated": "confidential"}.get(p.value("data.sensitivity"), p.value("data.sensitivity"))
    for c in p.components:
        out += [f"  - name: {c['name']}", f"    tier: {c['tier']}", f"    exposure: {c['exposure']}", f"    owner: {c.get('owner', 'app-team')}", f"    data_class: {data}", f"    role: {c['role']}"]
        if c["tier"] == "core" and c["overlap"] != "yes":
            out.append("    versions_can_overlap: false")
        if c["language"] != "unknown":
            out.append(f"    runtime_family: {c['language']}")
    out.append("waivers:" if p.gaps else "waivers: []")
    for g in p.gaps:
        out += [f"  - id: {g['id']}", f"    reason: {yaml_value(g['reason'])}", f"    lost_effect: {yaml_value(g['lost'])}", f"    alternative: {yaml_value(g['instead'])}"]
    return "\n".join(out) + "\n"


def permissions(p):
    out = ["# コンポーネントごとの権限と、外部への通信の許可表。ここにない権限と宛先は与えない", "version: 1", "components:"]
    for c in p.components:
        uses = [USE.fullmatch(u).groups() for u in c["uses"]]
        stores = [f"{k}/{n}:{op or 'read'}" for k, n, op in uses if k != "external"]
        egress = [] if c["role"] == "sandbox" else [f"{k}/{n}" for k, n, _ in uses]
        inbound = [f"edge:{x}" for x in c["paths"] or [f"/api/{c['name']}/*"]] if c["exposure"] == "public" else []
        out += [f"  {c['name']}:", f"    tier: {c['tier']}", f"    exposure: {c['exposure']}", f"    role: {c['role']}", f"    runtime_identity: id-{c['name']}", f"    inbound: {yaml_value(inbound)}",
                f"    store_queue_permissions: {yaml_value([] if c['role'] == 'sandbox' else stores)}", f"    static_storage_permissions: {yaml_value(['static-data:write'] if c['role'] == 'static-exporter' else [])}", "    secret_refs: []", f"    egress: {yaml_value(egress)}"]
    return "\n".join(out) + "\n"


def degradation(p):
    """段階と当番の決まりは、ひな形の値を使う。コンポーネントだけを差し替える。"""
    text = (ROOT / "skills/rapid-patch-workload/templates/degradation.yaml").read_text(encoding="utf-8")
    head, rest = text.split("\ncomponents:\n", 1)
    tail = re.split(r"\n(?=(?:#[^\n]*\n)*levels:)", rest, maxsplit=1)[1]
    items = []
    for c in p.components:
        why = "止まると、主な目的を果たせないため" if c["tier"] == "core" else "止まっても、ほかの機能は使えるため"
        items += [f"  {c['name']}:", f"    tier: {c['tier']}", f"    exposure: {c['exposure']}", f"    reason: {yaml_value(why)}", f"    auto_stop: {str(c['tier'] == 'aux').lower()}", f"    timeout_seconds: {2 if c['role'] in ('api', 'auth') else 30}", f"    fallback: {yaml_value(c['fallback'])}", f"    owner: {yaml_value(c.get('owner', 'app-team'))}"]
    return head + "\ncomponents:\n" + "\n".join(items) + "\n\n" + tail


def maintenance(p):
    text = (ROOT / "policy/maintenance.yaml").read_text(encoding="utf-8")
    if p.fixed and str(p.value("org.core_stop_when_exploited")) == "yes":
        rows = "".join(f'\n      {n}:\n        approved_by: "<ROLE>"\n        approved_on: "<YYYY-MM-DD>"\n        valid_days: 365\n        max_minutes: 30' for n in p.fixed)
        text = text.replace("\n    approvals: {}", f"\n    approvals:{rows}", 1)
    return re.sub(r'starts_at: "[^"]+"', f'starts_at: "{clock(p.value("usage.quiet_hour")) or "<HH:MM>"}"', text)


def canary(p):
    """共通の初期値を使う。前もって承認できると答えたコアには、承認を書く欄だけを作る。"""
    text = (ROOT / "policy/canary-defaults.yaml").read_text(encoding="utf-8")
    if p.stoppable and str(p.value("org.core_stop_when_exploited")) == "yes":
        rows = "".join(f'\n      {n}:\n        approved_by: "<ROLE>"\n        approved_on: "<YYYY-MM-DD>"\n        valid_days: 365' for n in p.stoppable)
        text = text.replace("\n    approvals: {}", f"\n    approvals:{rows}", 1)
    return text


def table(head, rows):
    cell = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(cell, r)) + " |" for r in rows)])


def proposal(p):
    s, fixed = p.a["system"], any(g["id"] == "B-4" for g in p.gaps)
    cloud, iac = str(p.value("system.cloud")), str(p.value("system.iac"))
    clouds = {"azure": "Azure", "aws": "AWS", "gcp": "Google Cloud"}
    iacs = {"bicep": "Bicep", "terraform": "Terraform", "cloudformation": "CloudFormation", "cdk": "CDK"}
    names = {"minimal": "最小構成", "standard": "標準構成", "hardened": "強化構成"}
    out = [f"# {s['name']} の構成案", "", "状態：案。決めることと、確かめていないことが残っている。もとにしたリファレンスアーキテクチャも、構想と検討の段階にあり、実機ではまだ確かめていない。", "", "## 目的", "", s["purpose"], "",
           "この案は、修正版ごとの影響確認とメンテナンスの調整をなくし、一定の時間のうちに自動で適用が終わる状態を目指す。", "",
           "## 構成", "", f"クラウドは {clouds.get(cloud, '未定')}、IaC は {iacs.get(iac, '未定')} を使う。", "", f"**{names[p.profile]}** を選んだ。理由は、{p.profile_why}ためである。", "", "![構成図](architecture.svg)", "",
           table(["部分", "すること", "区分", "公開", "言語", "台数", "平常の適用", "緊急の適用"], [(c["name"], c["purpose"], "コア" if c["tier"] == "core" else "補助", "する" if c["exposure"] == "public" else "しない", "未定" if c["language"] == "unknown" else c["language"], "1 台" if c["replicas"] == 1 else "2 台以上", c["normal"], c["emergency"]) for c in p.components]), ""]
    if p.added:
        out += ["次の部分は、答えから必要だと判断して足した。", "", *(f"- `{n}`：{w}" for n, w in p.added), ""]
    later = [c["name"] for c in p.components if c.get("already_split") is False]
    before = [x for x in (
        "コンテナで動かせるかを確かめる。動かせなければ、この案は成り立たない" if str(p.value("system.runs_in_containers")) != "yes" else "",
        f"{'、'.join(later)} を、ほかと別々に動かせる形に分ける。分けるまでは、全体を 1 つとして止め、適用する" if later else "",
        "主な操作を通すテストをそろえる。そろうまでは、更新の候補を人が確かめる" if str(p.value("tests.automated")) != "yes" else "",
        "起動するときに DB の形を変える処理を、起動から切り離す" if any("startup_migration" in c["reasons"] for c in p.components) else "",
        "1 件ごとの承認を、条件を決めた前もっての承認に変える" if p.value("org.change_approval") else "",
        "メンテナンス時間の承認を取り、掲示の文面を決める" if fixed else "") if x]
    if before:
        out += ["## 自動の適用を始める前に要ること", "", "次がそろうまでは、適用は自動にならない。下の時間の見込みも、そろったあとの値である。", "", *(f"{i}. {x}。" for i, x in enumerate(before, 1)), ""]
    out += ["## 適用にかかる時間の見込み", "", "どれも試算であり、測っていない。", "",
            table(["場面", "見込み"], [("平常の更新（混在できる部分）", "至急は待たない。そのほかは、公開から 24 時間以内に始まる。適用の時刻が来てから、長くて 1.5 時間"), *([("平常の更新（混在できないコア）", "適用の時刻が来てから、長くて 26 時間ほど（毎日のメンテナンス時間に適用する場合）")] if fixed else []), *([("緊急（補助）", "1 分で止まり、10 分ほどで直って再開する")] if any(c["tier"] == "aux" for c in p.components) else []), *([("緊急（混在できるコア）", "10 分ほど"), ("緊急（混在できるコアで、カナリアで 2 回外れた場合）", "前もっての承認があれば、15 分前に知らせ、30 分以内の停止で適用する。承認がなければ、人が応答するまで残る")] if p.stoppable else []), *([("緊急（混在できないコア）", "実際の悪用が確認され、前もっての承認があれば、15 分前に知らせ、30 分以内の停止で適用する。承認がなければ、人が承認してから 30 分以内。応答がなければ、次のメンテナンス時間まで残る")] if fixed else [])]), ""]
    out += ["## 条件を満たせない所と、代わりの方法", ""]
    out += [table(["満たせない所", "理由", "受け入れること", "代わりの方法"], [(g["title"], g["reason"], g["lost"], g["instead"]) for g in p.gaps]), ""] if p.gaps else ["なし。", ""]
    core = "、".join(c["name"] for c in p.components if c["tier"] == "core")
    out += ["## 修正版の公開が予告されたとき", "", f"影響がとても大きいと考えられる場合は、{core} を公開の前から止めて待てる。止めるかどうかは人が決め、そのあとは自動で進む。この方法は設計だけで、動かして試していない。", "",
            "予告を自動で読み取る仕組みは、まだない。使っている部品の公式の告知（メーリングリストなど）を登録し、受け取る人と、不在や夜間に代わりに見る人を決めておくことが、出発点になる。" + ("" if str(p.value("org.notice_watch")) in ("unknown", "none") else f"いまの気づき方は「{p.value('org.notice_watch')}」である。"), "",
            "1. 告知を受け取った人が、当番に知らせる。", "2. 担当者が、止める時刻、期限、担当者だけで延ばせる上限を決め、承認を得て掲示する。", "3. 予定の時刻に止め、5 分ごとに公開を調べる。",
            "4. 公開されたら、止めたまま再ビルド、テスト、適用を行い、新版で再開する。", "5. 期限までに公開されず、危険も増えていなければ、元の版で再開し、計画し直す。", "6. 公開されたのに適用できなければ、止めたまま人を呼ぶ。", ""]
    away, manual, busy = p.value("org.oncall") != "always", str(p.value("tests.automated")) != "yes", str(p.value("usage.busy_times"))
    if manual:
        out += ["自動のテストがそろうまでは、4 でも自動では再開せず、人が確かめてから再開する。", ""]
    if away:
        out += [("夜間に応答できる人がいないので、適用に成功しても失敗しても、翌営業日まで止まり続けることがある。" if manual else "夜間に応答できる人がいないので、6 では翌営業日まで止まり続けることがある。") + "承認するときに、このことにも同意を取る。"
                + (f"止めたくない時間帯（{busy}）の前の夜に当たるときは、止めないか、その日だけ担当者を置く。" if busy not in ("unknown", "none") else ""), ""]
    out += ["## 前もって決めること", "", "- 修正版を受け入れる条件（`policy/triage.yaml`、`policy/canary-defaults.yaml` は初期値）", "- カナリアで 2 回外れたあとに、戻すかメンテナンスに入るか（`policy/canary-defaults.yaml` の `after_second_failure`）", "- 当番の順番と、応答がないときの動作（`policy/degradation.yaml`）"]
    out += [f"- 悪用が確認されたときに、{'、'.join(p.stoppable)} を止めて適用する承認（`policy/canary-defaults.yaml` の `approvals`）。止まる長さの上限と、適用できなければ人が応答するまで止まり続けることにも、同意を取る"] if p.stoppable else []
    out += [f"- 実際の悪用が確認されたときに、{'、'.join(p.fixed)} を止めて適用する承認（`policy/maintenance.yaml` の `emergency.preapproved.approvals`）。止まる長さの上限と、適用できなければ翌営業日まで止まり続けることがある点にも、同意を取る"] if p.fixed else []
    out += ["- メンテナンス時間の時刻、長さ、掲示の文面、承認する人（`policy/maintenance.yaml`）"] if fixed else []
    out += ["- 至急でない修正版を、どの条件なら何時間待たせるか（`policy/update-schedule.yaml` は例。至急は待たず、長くても 24 時間）", "- 公式の告知を受け取る人と、不在のときに代わりに見る人", "- 修正版の公開が予告されたときに、予約する担当と承認する人（書式の例は `policy/reservation.example.yaml`）", "", "## 確かめていないこと", ""]
    out += [f"{i}. {x}" for i, x in enumerate(p.open_items(), 1)] or ["なし。"]
    out += ["", "## 次にすること", "", "1. 上の「確かめていないこと」を埋め、この案を作り直す。", "2. 案に合意したら、IaC とパイプラインを作る。", "3. 準拠検証ツールで確かめ、書き手とは別の担当がレビューする。", ""]
    return "\n".join(out)


def decided_by_people(path):
    """人が書いた承認か、外れたあとの方針が入っているか。入っていれば、作り直しで消さない。"""
    try:
        data = load_yaml_file(path) or {}
    except YamlParseError:
        return True  # 読めない形に直してあるときも、消さずに残す
    plan = data.get("after_second_failure") or {}
    approvals = [data.get("approval") or {}, *((get(plan, "when_exploited.approvals") or {}).values()), *((get(data, "emergency.preapproved.approvals") or {}).values())]
    signed = any(isinstance(a, dict) and a.get("approved_by") and not str(a["approved_by"]).startswith("<") for a in approvals)
    return bool(signed or plan.get("components") or plan.get("default", "rollback") != "rollback")


def write(p, out):
    """書き出したファイルの名前を返す。人の承認や方針が入ったファイルは残し、新しい案を .new.yaml に書く。"""
    out = pathlib.Path(out)
    (out / "policy").mkdir(parents=True, exist_ok=True)
    files = {"proposal.md": proposal(p), "architecture.svg": diagram.draw(p), "rapid-patch.yaml": manifest(p), "policy/permissions.yaml": permissions(p), "policy/degradation.yaml": degradation(p), "policy/canary-defaults.yaml": canary(p)}
    if any(g["id"] == "B-4" for g in p.gaps):
        files["policy/maintenance.yaml"] = maintenance(p)
    for name in ("policy/canary-defaults.yaml", "policy/maintenance.yaml"):
        old = out / name
        if name in files and old.exists() and old.read_text(encoding="utf-8") != files[name] and decided_by_people(old):
            files[name.replace(".yaml", ".new.yaml")] = files.pop(name)
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")
    copies = {"triage.yaml": "triage.yaml", "reservation.yaml": "reservation.example.yaml"}
    for name, to in copies.items():
        shutil.copyfile(ROOT / "policy" / name, out / "policy" / to)
    # ワークロードごとに書き直すファイルなので、もうあれば残す
    schedule = out / "policy/update-schedule.yaml"
    if not schedule.exists():
        shutil.copyfile(ROOT / "policy/update-schedule.yaml", schedule)
    return [*files, *(f"policy/{x}" for x in copies.values()), "policy/update-schedule.yaml"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    q = sub.add_parser("questions")
    q.add_argument("answers", nargs="?")
    q.add_argument("--limit", type=int, default=5)
    c = sub.add_parser("check")
    c.add_argument("answers")
    w = sub.add_parser("propose")
    w.add_argument("answers")
    w.add_argument("--out", required=True)
    a = parser.parse_args()
    try:
        # はじめて聞くときは、答えのファイルがまだない
        first = a.command == "questions" and a.answers and not pathlib.Path(a.answers).exists()
        answers = (load_yaml_file(a.answers) or {}) if a.answers and not first else {}
    except (OSError, YamlParseError) as e:
        print(f"NG 答えのファイルを読めない: {e}")
        return 2
    if a.command == "questions":
        left = questions(answers)
        for x in left[:a.limit]:
            print(f"- {x['id']}{'（必須）' if x.get('required') else '（構成を左右する）' if x.get('decides') else ''}: {x['ask']}")
            for key, label in (("why", "理由"), ("options", "選択肢"), ("default", "答えがないとき")):
                if key in x:
                    print(f"    {label}: {', '.join(map(str, x[key])) if isinstance(x[key], list) else x[key]}")
        print(f"残り {len(left)} 問（必須 {sum(bool(x.get('required')) for x in left)} 問、構成を左右するもの {sum(bool(x.get('decides')) for x in left)} 問）")
        return 0
    bad = problems(answers)
    if bad:
        print("\n".join(f"NG {b}" for b in bad))
        return 1
    if a.command == "check":
        print("OK")
        return 0
    p = Plan(answers)
    names = write(p, a.out)
    print("\n".join(f"書いた: {pathlib.Path(a.out) / f}" for f in names))
    for f in names:
        if f.endswith(".new.yaml"):
            print(f"確かめる: {f.replace('.new.yaml', '.yaml')} には、人が書いた承認か方針があるので残した。{f} と見比べて、要る所を移す")
    print(f"プロファイル {p.profile}、代わりの方法で補う所 {len(p.gaps)}、確かめていないこと {len(p.open_items())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
