"""Data models and JSON/Markdown renderers for conformance checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    ERROR = "ERROR"
    WARN = "WARN"
    INFO = "INFO"


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    SKIP = "SKIP"


@dataclass
class Finding:
    rule_id: str
    status: Status
    severity: Severity
    message: str
    file: str | None = None
    line: int | None = None
    remediation: str | None = None
    ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "status": self.status.value,
            "severity": self.severity.value,
            "message": self.message,
            "file": self.file,
            "line": self.line,
            "remediation": self.remediation,
            "ref": self.ref,
        }


@dataclass
class ManualCheckItem:
    item_id: str
    level: str
    category: str
    summary: str
    how_to_verify: str
    ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CheckReport:
    mode: str
    target: str
    profile: str | None
    workload_name: str | None
    findings: list[Finding] = field(default_factory=list)
    manual_checks: list[ManualCheckItem] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.status == Status.FAIL and f.severity == Severity.ERROR)

    @property
    def warn_count(self) -> int:
        return sum(
            1
            for f in self.findings
            if (f.status == Status.WARN) or (f.status == Status.FAIL and f.severity == Severity.WARN)
        )

    @property
    def pass_count(self) -> int:
        return sum(1 for f in self.findings if f.status == Status.PASS)

    @property
    def skip_count(self) -> int:
        return sum(1 for f in self.findings if f.status == Status.SKIP)

    def exit_code(self, strict_warnings: bool = False) -> int:
        if self.error_count > 0:
            return 1
        if strict_warnings and self.warn_count > 0:
            return 1
        return 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "target": self.target,
            "workload_name": self.workload_name,
            "profile": self.profile,
            "summary": {
                "pass": self.pass_count,
                "warn": self.warn_count,
                "error": self.error_count,
                "skip": self.skip_count,
                "manual_checks": len(self.manual_checks),
            },
            "findings": [f.to_dict() for f in self.findings],
            "manual_checks": [m.to_dict() for m in self.manual_checks],
        }

    def to_markdown(self) -> str:
        lines: list[str] = []
        lines.append("# 準拠検証レポート")
        lines.append("")
        lines.append(f"- モード：`{self.mode}`")
        lines.append(f"- 対象：`{self.target}`")
        if self.workload_name:
            lines.append(f"- ワークロード：`{self.workload_name}`")
        if self.profile:
            lines.append(f"- プロファイル：`{self.profile}`")
        lines.append(
            f"- 集計：PASS {self.pass_count} / WARN {self.warn_count} / "
            f"ERROR {self.error_count} / SKIP {self.skip_count} / 要人手確認 {len(self.manual_checks)}"
        )
        lines.append("")
        lines.append("## 自動検査結果")
        lines.append("")
        if not self.findings:
            lines.append("結果はない。")
        else:
            lines.append("| ID | 状態 | 重要度 | 場所 | 内容 | 対処 |")
            lines.append("|---|---|---|---|---|---|")
            for f in self.findings:
                loc = "-"
                if f.file:
                    loc = f"`{f.file}:{f.line}`" if f.line else f"`{f.file}`"
                msg = _escape_md_cell(f.message)
                rem = _escape_md_cell(f.remediation or "-")
                lines.append(
                    f"| `{f.rule_id}` | {f.status.value} | {f.severity.value} | {loc} | {msg} | {rem} |"
                )
        lines.append("")
        if self.manual_checks:
            lines.append("## 要人手確認リスト（層 3）")
            lines.append("")
            lines.append("| ID | 要件レベル | 区分 | 確認内容 | 確認方法 | 参照 |")
            lines.append("|---|---|---|---|---|---|")
            for m in self.manual_checks:
                lines.append(
                    f"| `{m.item_id}` | {m.level} | {m.category} | "
                    f"{_escape_md_cell(m.summary)} | {_escape_md_cell(m.how_to_verify)} | "
                    f"{_escape_md_cell(m.ref or '-')} |"
                )
            lines.append("")
        return "\n".join(lines)


def _escape_md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()
