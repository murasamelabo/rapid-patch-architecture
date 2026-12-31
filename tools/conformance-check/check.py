#!/usr/bin/env python3
"""CLI entrypoint for rapid-patch reference architecture conformance checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

sys.dont_write_bytecode = True

from conformance_check.checks.bicep_check import check_bicep
from conformance_check.checks.container_check import check_containers
from conformance_check.checks.frontend_check import check_frontend
from conformance_check.checks.manifest_check import check_manifest
from conformance_check.checks.permissions_check import check_permissions
from conformance_check.checks.policy_check import check_policies
from conformance_check.checks.terraform_check import check_terraform
from conformance_check.checks.workflow_check import check_workflows
from conformance_check.manifest import WorkloadManifest, load_manifest
from conformance_check.manual_checks import generate_manual_checks
from conformance_check.models import CheckReport
from conformance_check.probes.http_probe import run_probes
from conformance_check.yaml_lite import YamlParseError, load_yaml_file


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="即時パッチ適用リファレンスアーキテクチャ準拠検証ツール（層 1・層 2・層 3）"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_static = sub.add_parser("static", help="層 1（静的検査）と層 3（要人手確認リスト）を実行する")
    p_static.add_argument("target_dir", help="検証対象のディレクトリ")
    p_static.add_argument(
        "--manifest",
        default=None,
        help="マニフェストファイルのパス（明示時は cwd 基準→target_dir 基準で解決。未存在は終了コード 2）",
    )
    p_static.add_argument("--format", choices=("markdown", "json"), default="markdown", help="出力形式")
    p_static.add_argument("--output", help="レポート出力先ファイルパス（省略時は標準出力）")
    p_static.add_argument("--strict-warnings", action="store_true", help="WARN が 1 件以上でも終了コード 1 を返す")

    p_probe = sub.add_parser("probe", help="層 2（実行時 HTTP プローブ検査）を実行する")
    p_probe.add_argument("--config", required=True, help="プローブ設定 YAML ファイルのパス")
    p_probe.add_argument(
        "--manifest",
        default=None,
        help="特性フラグを参照するマニフェストファイル（cwd 基準→config 親ディレクトリ基準で解決。未存在は終了コード 2）",
    )
    p_probe.add_argument("--format", choices=("markdown", "json"), default="markdown", help="出力形式")
    p_probe.add_argument("--output", help="レポート出力先ファイルパス（省略時は標準出力）")
    p_probe.add_argument("--strict-warnings", action="store_true", help="WARN が 1 件以上でも終了コード 1 を返す")

    return parser


def _write_report(report: CheckReport, fmt: str, output_path: str | None) -> None:
    rendered = (
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"
        if fmt == "json"
        else report.to_markdown()
    )
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


def _resolve_explicit_manifest(manifest_arg: str, fallback_base: Path) -> Path:
    mp = Path(manifest_arg)
    if mp.is_absolute():
        if mp.is_file():
            return mp
        raise FileNotFoundError(f"manifest not found: {mp}")
    cwd_candidate = Path.cwd() / mp
    if cwd_candidate.is_file():
        return cwd_candidate.resolve()
    base_candidate = fallback_base / mp
    if base_candidate.is_file():
        return base_candidate.resolve()
    raise FileNotFoundError(f"manifest not found: {manifest_arg} (checked {cwd_candidate} and {base_candidate})")


def run_static(target_dir: Path, manifest_arg: str | None) -> CheckReport:
    manifest: WorkloadManifest | None = None
    if manifest_arg is not None:
        manifest_path = _resolve_explicit_manifest(manifest_arg, target_dir)
        manifest = load_manifest(manifest_path)
    else:
        default_path = target_dir / "rapid-patch.yaml"
        if default_path.is_file():
            manifest = load_manifest(default_path)

    findings = []
    findings.extend(check_manifest(manifest))
    findings.extend(check_containers(target_dir, manifest))
    findings.extend(check_workflows(target_dir, manifest))
    findings.extend(check_policies(target_dir, manifest))
    findings.extend(check_permissions(target_dir, manifest))
    findings.extend(check_frontend(target_dir, manifest))
    findings.extend(check_bicep(target_dir, manifest))
    findings.extend(check_terraform(target_dir, manifest))

    manual_checks = generate_manual_checks(manifest)
    return CheckReport(
        mode="static",
        target=str(target_dir),
        profile=manifest.profile if manifest else None,
        workload_name=manifest.name if manifest else None,
        findings=findings,
        manual_checks=manual_checks,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "static":
            target_dir = Path(args.target_dir).resolve()
            if not target_dir.is_dir():
                print(f"error: target_dir is not a directory: {target_dir}", file=sys.stderr)
                return 2
            report = run_static(target_dir, args.manifest)
            _write_report(report, args.format, args.output)
            return report.exit_code(strict_warnings=args.strict_warnings)

        if args.command == "probe":
            config_path = Path(args.config).resolve()
            if not config_path.is_file():
                print(f"error: probe config not found: {config_path}", file=sys.stderr)
                return 2
            cfg = load_yaml_file(config_path)
            if not isinstance(cfg, dict):
                print(f"error: probe config root must be a YAML mapping: {config_path}", file=sys.stderr)
                return 2
            manifest: WorkloadManifest | None = None
            if args.manifest is not None:
                mp = _resolve_explicit_manifest(args.manifest, config_path.parent)
                manifest = load_manifest(mp)
            findings = run_probes(cfg, manifest)
            report = CheckReport(
                mode="probe",
                target=str(config_path),
                profile=manifest.profile if manifest else None,
                workload_name=manifest.name if manifest else None,
                findings=findings,
                manual_checks=[],
            )
            _write_report(report, args.format, args.output)
            return report.exit_code(strict_warnings=args.strict_warnings)
    except (FileNotFoundError, YamlParseError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
