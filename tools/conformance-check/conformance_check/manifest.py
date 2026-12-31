"""Manifest (rapid-patch.yaml) loading and normalization."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .yaml_lite import load_yaml_file

VALID_PROFILES = ("minimal", "standard", "hardened")
VALID_CLOUDS = ("azure", "aws", "gcp", "multi", "unspecified")
VALID_TIERS = ("core", "aux")
VALID_EXPOSURES = ("public", "internal")
VALID_ROLES = ("api", "worker", "sandbox", "relay", "projection", "job", "static-exporter", "auth")

FEATURE_KEYS = (
    "has_ui",
    "has_browser_signin",
    "uses_static_storage",
    "uses_static_export",
    "uses_async_writes",
    "uses_read_models",
    "parses_user_files",
    "uses_l3_degradation",
    "uses_private_registry",
)

_UNSET = object()


@dataclass
class ComponentSpec:
    name: str
    tier: str
    exposure: str
    owner: str
    data_class: str
    role: Any = None
    role_provided: bool = False
    runtime_family: str | None = None
    # 新旧の版を同時に動かせるか。false と書いたものだけを、動かせないとみなす
    versions_can_overlap: bool = True


@dataclass
class WaiverSpec:
    waiver_id: str
    reason: str
    lost_effect: str
    alternative: str


@dataclass
class WorkloadManifest:
    raw: dict[str, Any]
    source_path: str
    version: Any
    name: str
    cloud: str
    profile: str
    features: dict[str, bool] = field(default_factory=dict)
    paths: dict[str, Any] = field(default_factory=dict)
    components: list[ComponentSpec] = field(default_factory=list)
    waivers: list[WaiverSpec] = field(default_factory=list)
    invalid_components: list[tuple[int, Any]] = field(default_factory=list)
    invalid_waivers: list[tuple[int, Any]] = field(default_factory=list)

    def feature(self, key: str) -> bool:
        return bool(self.features.get(key, False))

    def component_names(self) -> list[str]:
        return [c.name for c in self.components if c.name]

    def resolve_path(self, target_dir: Path, key: str, default: str) -> Path:
        raw_val = self.paths.get(key)
        if isinstance(raw_val, str) and raw_val.strip():
            p = Path(raw_val)
            return p if p.is_absolute() else target_dir / p
        return target_dir / default

    def resolve_path_list(self, target_dir: Path, key: str) -> list[Path] | None:
        raw_val = self.paths.get(key)
        if raw_val is None:
            return None
        if isinstance(raw_val, str):
            raw_list = [raw_val]
        elif isinstance(raw_val, list):
            raw_list = [x for x in raw_val if isinstance(x, str)]
        else:
            return None
        out: list[Path] = []
        for entry in raw_list:
            p = Path(entry)
            out.append(p if p.is_absolute() else target_dir / p)
        return out


def load_manifest(path: Path) -> WorkloadManifest:
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: manifest root must be a YAML mapping")

    workload = data.get("workload") if isinstance(data.get("workload"), dict) else {}
    raw_features = data.get("features") if isinstance(data.get("features"), dict) else {}
    features: dict[str, bool] = {}
    for key in FEATURE_KEYS:
        val = raw_features.get(key, False)
        features[key] = val if isinstance(val, bool) else False

    raw_paths = data.get("paths") if isinstance(data.get("paths"), dict) else {}

    components: list[ComponentSpec] = []
    invalid_components: list[tuple[int, Any]] = []
    raw_components = data.get("components")
    if isinstance(raw_components, list):
        for idx, item in enumerate(raw_components, start=1):
            if not isinstance(item, dict):
                invalid_components.append((idx, item))
                continue
            role_provided = "role" in item
            raw_role = item.get("role", _UNSET)
            if not role_provided or raw_role is None:
                role_val: Any = None
                if role_provided and raw_role is None:
                    role_val = ""
            elif isinstance(raw_role, str):
                role_val = raw_role.strip()
            else:
                role_val = raw_role
            components.append(
                ComponentSpec(
                    name=str(item.get("name", "") or "").strip(),
                    tier=str(item.get("tier", "") or "").strip(),
                    exposure=str(item.get("exposure", "") or "").strip(),
                    owner=str(item.get("owner", "") or "").strip(),
                    data_class=str(item.get("data_class", "") or "").strip(),
                    role=role_val,
                    role_provided=role_provided,
                    runtime_family=(
                        str(item["runtime_family"]).strip()
                        if isinstance(item.get("runtime_family"), str) and item["runtime_family"].strip()
                        else None
                    ),
                    versions_can_overlap=item.get("versions_can_overlap") is not False,
                )
            )

    waivers: list[WaiverSpec] = []
    invalid_waivers: list[tuple[int, Any]] = []
    raw_waivers = data.get("waivers")
    if isinstance(raw_waivers, list):
        for idx, item in enumerate(raw_waivers, start=1):
            if not isinstance(item, dict):
                invalid_waivers.append((idx, item))
                continue
            waivers.append(
                WaiverSpec(
                    waiver_id=str(item.get("id", "") or "").strip(),
                    reason=str(item.get("reason", "") or "").strip(),
                    lost_effect=str(item.get("lost_effect", "") or "").strip(),
                    alternative=str(item.get("alternative", "") or "").strip(),
                )
            )

    return WorkloadManifest(
        raw=data,
        source_path=str(path),
        version=data.get("version"),
        name=str(workload.get("name", "") or "").strip(),
        cloud=str(workload.get("cloud", "unspecified") or "unspecified").strip(),
        profile=str(workload.get("profile", "") or "").strip(),
        features=features,
        paths=raw_paths,
        components=components,
        waivers=waivers,
        invalid_components=invalid_components,
        invalid_waivers=invalid_waivers,
    )
