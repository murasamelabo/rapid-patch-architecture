#!/usr/bin/env python3
"""評価の作業表を作り、埋め残しがないかを確かめる。

  evaluate.py start <対象のフォルダー> [--manifest rapid-patch.yaml] --out review.md
  evaluate.py finish review.md
"""
import argparse
import pathlib
import re
import sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/conformance-check"))
import check  # noqa: E402
from conformance_check.manifest import WorkloadManifest  # noqa: E402,F401
from conformance_check.models import Severity, Status  # noqa: E402

VERDICTS = ("満たす", "足りない", "確かめられない", "対象外")
VAGUE = re.compile(r"^(問題な(し|さそう)|OK|ok|良い|特になし|なし|-)$")
# 自動の検査にも、準拠検証の一覧にもないが、自動の適用を止めやすいもの
EXTRA = (
    ("OP-01", "修正版ごとの会議、影響確認の依頼、1 件ごとの承認が残っていない", "運用の文書、手順書、変更管理の決まりを読む"),
    ("OP-02", "動いているコンテナの中身を、直接書き換える運用がない", "緊急時の手順を読む。書き換えは、再起動や次の適用で消える"),
    ("OP-03", "人が応答しないときの動作を、実際に行う仕組みがある", "設定だけでなく、動かすプログラムと、試した記録を探す"),
    ("OP-04", "許可表と IaC の内容（実行 ID、権限、外部への通信、入口のパス）が一致している", "policy/permissions.yaml と IaC を並べて比べる"),
    ("OP-05", "公開が予告された修正版に、人が前もって備える手順がある", "予約、掲示、念のための停止、解除の手順を探す"),
    ("OP-06", "カナリアで 2 回外れたあとの動きと、切り替えたあとの見守りを、実際に行う仕組みがある", "policy/canary-defaults.yaml と、動かすプログラム、試した記録を照らし合わせる。コアを止める承認が、適用できなければ止まり続けることにも同意しているかを読む"),
)
SUMMARY = ("結論", "先に直すこと", "よくできていること", "確かめられなかったこと")


def cell(v):
    return str(v or "").replace("|", "\\|").replace("\n", " ")


def invariants():
    """不変条件の番号、内容、確かめ方。docs/delivery.md を正とする。"""
    text = (ROOT / "docs/delivery.md").read_text(encoding="utf-8")
    return [(i, a, re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", b)) for i, a, b in re.findall(r"^\| (I-\d\d) \| (.+?) \| (.+) \|$", text, re.M)]


def start(target, manifest, out):
    target, out = pathlib.Path(target).resolve(), pathlib.Path(out)
    if out.exists():
        raise SystemExit(f"NG {out} がすでにある。上書きしないので、別の名前にする")
    report = check.run_static(target, str(pathlib.Path(manifest).resolve()) if manifest else None)
    bad = sorted((f for f in report.findings if f.severity in (Severity.ERROR, Severity.WARN)), key=lambda f: f.severity != Severity.ERROR)
    failed = {f.rule_id for f in bad}
    passed = sorted({(f.rule_id, f.message) for f in report.findings if f.status == Status.PASS and f.rule_id not in failed})
    skipped = sorted({(f.rule_id, f.message) for f in report.findings if f.status == Status.SKIP})
    lines = ["# 評価の作業表", "", f"対象：{report.workload_name or target.name}　プロファイル：{report.profile or '不明'}", "", "## まとめ", ""]
    for s in SUMMARY:
        lines += [f"### {s}", "", "（ここに書く）", ""]
    lines += ["## 自動の検査で見つかったこと", "", "ファイルをたどって、本当に問題かを確かめる。指摘のとおりなら「足りない」、誤った指摘なら「満たす」とし、根拠に理由を書く。", "", "| 番号 | 重さ | 内容 | 場所 | 判定 | 根拠 |", "|---|---|---|---|---|---|"]
    lines += [f"| {f.rule_id} | {f.severity.value} | {cell(f.message)} | {cell(f.file) or '-'}{':' + str(f.line) if f.line else ''} |  |  |" for f in bad]
    lines += ["", "## 守れているかを確かめる不変条件", "", "破っているものがあれば、最初に直す。", "", "| 番号 | 区分 | 内容 | 確かめ方 | 判定 | 根拠 |", "|---|---|---|---|---|---|"]
    lines += [f"| {i} | 不変条件 | {cell(a)} | {cell(b)} |  |  |" for i, a, b in invariants()]
    lines += ["", "## 人か AI が確かめること", "", "| 番号 | 要件レベル | 内容 | 確かめ方 | 判定 | 根拠 |", "|---|---|---|---|---|---|"]
    lines += [f"| {m.item_id} | {cell(m.level)} | {cell(m.summary)} | {cell(m.how_to_verify)} |  |  |" for m in report.manual_checks]
    lines += [f"| {i} | 運用 | {a} | {b} |  |  |" for i, a, b in EXTRA]
    lines += ["", "## ほかに見つけたこと", "", "上のどれにも当てはまらない問題を、同じ形の行で足す。番号は `X-01` から付ける。", "", "| 番号 | 重さ | 内容 | 場所 | 判定 | 根拠 |", "|---|---|---|---|---|---|", "", "## 自動の検査で問題が見つからなかったこと", "", "調べたのは、書かれている範囲だけである。", ""]
    lines += [f"- {i}：{m}" for i, m in passed] or ["- なし"]
    lines += ["", "調べられなかったもの。", ""] + ([f"- {i}：{m}" for i, m in skipped] or ["- なし"])
    ids = re.findall(r"^\| ((?:[A-Z]+-\d+))", "\n".join(lines), re.M)
    lines += ["", f"<!-- 行の番号（消さない）: {' '.join(ids)} -->"]
    lines += ["", f"判定は、{'、'.join(VERDICTS)} のどれかにする。", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"書いた: {out}（自動で見つかったこと {len(bad)} 件、確かめること {len(ids) - len(bad)} 件）")
    return 0


def finish(path):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    wrong, count, seen = [], dict.fromkeys(VERDICTS, 0), []
    for line in text.split("\n"):
        c = [x.strip() for x in re.split(r"(?<!\\)\|", line)[1:-1]]
        if len(c) != 6 or c[0] in ("番号", "") or set(c[0]) == {"-"}:
            continue
        verdict, basis = c[4], c[5]
        seen.append(c[0])
        if verdict not in VERDICTS:
            wrong.append(f"{c[0]}: 判定が空か、決めた言葉ではない（{verdict or '空'}）")
        else:
            count[verdict] += 1
            if len(basis) < 8 or VAGUE.match(basis):
                wrong.append(f"{c[0]}: 根拠が足りない（{basis or '空'}）")
            elif verdict == "満たす" and not re.search(r"[\w-]+[./][\w-]+|確かめ|確認|読ん|試し|実行", basis):
                wrong.append(f"{c[0]}: 満たすと判断した場所（ファイルと行）か、確かめた方法がない")
    m = re.search(r"<!-- 行の番号（消さない）: (.*?) -->", text)
    if not m:
        wrong.append("行の番号の一覧が消えている。作業表を作り直す")
    else:
        want = m[1].split()
        wrong += [f"{i}: 行が消えている" for i in dict.fromkeys(want) if want.count(i) > seen.count(i)]
    for s in SUMMARY:
        m = re.search(rf"^### {s}\n+(.*?)(?=^#|\Z)", text, re.M | re.S)
        if not m or not m[1].strip() or "（ここに書く）" in m[1]:
            wrong.append(f"まとめの「{s}」を書いていない")
    print("\n".join(f"NG {w}" for w in wrong) or "OK すべて埋まっている")
    print("、".join(f"{k} {v}" for k, v in count.items()))
    return 1 if wrong else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("start")
    s.add_argument("target")
    s.add_argument("--manifest")
    s.add_argument("--out", required=True)
    f = sub.add_parser("finish")
    f.add_argument("review")
    a = p.parse_args()
    return start(a.target, a.manifest, a.out) if a.command == "start" else finish(a.review)


if __name__ == "__main__":
    sys.exit(main())
