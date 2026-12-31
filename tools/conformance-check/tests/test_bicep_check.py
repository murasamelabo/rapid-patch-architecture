"""Tests for Azure Bicep static checks (AZ-01..AZ-08) including P2-01..P2-05 edge cases."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_ROOT))

from conformance_check.checks.bicep_check import check_bicep  # noqa: E402
from conformance_check.manifest import load_manifest  # noqa: E402
from conformance_check.models import Severity, Status  # noqa: E402


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


GOOD_DIGEST = "sha256:" + "c" * 64


class TestBicepCheck(unittest.TestCase):
    def test_valid_bicep_with_comments_and_nested_interpolation_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: shop
  cloud: azure
  profile: hardened
features:
  uses_static_storage: true
  uses_private_registry: true
components:
  - name: core-api
    tier: core
    exposure: public
    owner: core-team
    data_class: confidential
""",
            )
            _write(
                root / "templates" / "azure" / "platform" / "main.bicep",
                """
// image: 'acr/bad:latest'
// publicNetworkAccess: 'Enabled'
// subject: 'repo:org/*:ref:refs/heads/*'
/*
Password=incomment
*/
var commonTags = {
  service: 'shop'
  component: 'platform'
  tier: 'core'
  exposure: 'internal'
  'data-class': 'confidential'
  owner: 'plat-team'
}
var nested = '${commonTags['service']}'

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-shop'
  location: 'japaneast'
  tags: union(commonTags, { component: toLower('ENV') })
  properties: {
    publicNetworkAccess: 'Disabled'
  }
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'acrshop'
  location: 'japaneast'
  tags: commonTags
  properties: {
    adminUserEnabled: false
    anonymousPullEnabled: false
    publicNetworkAccess: 'Disabled'
  }
}

resource st 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: 'stshop'
  location: 'japaneast'
  tags: commonTags
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
  }
}

resource fic 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  name: 'fic-build'
  properties: {
    subject: 'repo:org/repo:environment:build'
  }
}
""",
            )
            _write(
                root / "templates" / "azure" / "app" / "apps.bicep",
                f"""
var tagsA = {{
  service: 'shop'
  component: 'core-api'
  tier: 'core'
  exposure: 'public'
  'data-class': 'confidential'
  owner: 'core-team'
}}

resource appA 'Microsoft.App/containerApps@2024-03-01' = {{
  name: 'ca-core-api'
  tags: tagsA
  identity: {{
    type: 'UserAssigned'
    userAssignedIdentities: {{
      '${{idA.id}}': {{}}
    }}
  }}
  properties: {{
    configuration: {{
      ingress: {{
        external: false
      }}
    }}
    template: {{
      containers: [
        {{
          name: 'core-api'
          image: 'acrshop.azurecr.io/core-api@{GOOD_DIGEST}'
        }}
      ]
    }}
  }}
}}
""",
            )
            findings = check_bicep(root, load_manifest(mp))
            bad = [f for f in findings if f.status in (Status.FAIL, Status.WARN)]
            self.assertEqual(bad, [], msg=str(bad))

    def test_bicep_catches_loops_conditionals_comment_bypass_https_accountkey_and_all_open_ip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: bad
  cloud: azure
  profile: hardened
features:
  uses_static_storage: true
  uses_private_registry: true
components:
  - name: api
    tier: core
    exposure: public
    owner: team
    data_class: public
""",
            )
            _write(
                root / "templates" / "azure" / "platform" / "app-gateway" / "bad.bicep",
                """
param paramTags object
param acr string
var s2 = 'https://example.com;AccountKey=abc123456789'

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-bad'
  tags: union(paramTags, { component: 'env' })
  properties: {
    publicNetworkAccess: 'Enabled'
  }
}

resource appLoop 'Microsoft.App/containerApps@2024-03-01' = [for c in ['a']: {
  name: 'app-${c}'
  identity: {
    // type: 'UserAssigned'
    type: 'SystemAssigned'
  }
  properties: {
    configuration: {
      ingress: {
        external: true
        ipSecurityRestrictions: [
          {
            ipAddressRange: '0.0.0.0/0'
            action: 'Allow'
          }
        ]
        traffic: []
      }
    }
    template: {
      containers: [
        {
          name: 'c1'
          image: '${acr}/app1:latest'
        }
      ]
    }
  }
}]

resource appCond 'Microsoft.App/containerApps@2024-03-01' = if (true) {
  name: 'app-cond'
  properties: {
    template: {
      containers: [
        {
          name: 'c2'
          image: 'acrbad.azurecr.io/app2:v1'
        }
      ]
    }
  }
}
""",
            )
            findings = check_bicep(root, load_manifest(mp))
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL and f.severity == Severity.ERROR}
            warn_ids = {f.rule_id for f in findings if f.status == Status.WARN}
            self.assertTrue({"AZ-01", "AZ-02", "AZ-03", "AZ-05"}.issubset(failed_ids), msg=str(findings))
            self.assertTrue({"AZ-02", "AZ-07"}.issubset(warn_ids), msg=str(findings))
            # Ensure AccountKey with https:// prefix was caught
            self.assertTrue(any("接続文字列" in f.message for f in findings if f.rule_id == "AZ-05"))
            # Ensure comment `// type: 'UserAssigned'` did NOT bypass SystemAssigned
            self.assertTrue(any("appLoop" in f.message and "UserAssigned" in f.message for f in findings if f.rule_id == "AZ-05"))

    def test_bicep_warns_when_security_props_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: omit
  cloud: azure
  profile: minimal
features:
  uses_static_storage: true
components:
  - name: api
    tier: core
    exposure: public
    owner: team
    data_class: public
""",
            )
            _write(
                root / "templates" / "azure" / "platform" / "omit.bicep",
                """
var commonTags = {
  service: 'omit'
  component: 'platform'
  tier: 'core'
  exposure: 'internal'
  'data-class': 'public'
  owner: 'team'
}
resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-omit'
  tags: commonTags
  properties: {}
}
resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'acromit'
  tags: commonTags
  properties: {}
}
resource st 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: 'stomit'
  tags: commonTags
  properties: {}
}
""",
            )
            findings = check_bicep(root, load_manifest(mp))
            warn_ids = {f.rule_id for f in findings if f.status == Status.WARN}
            self.assertTrue({"AZ-03", "AZ-04", "AZ-06"}.issubset(warn_ids))

    def test_ip_restrictions_per_entry_nested_if_and_single_line_tags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: r2bicep
  cloud: azure
  profile: standard
features:
  uses_static_storage: false
components:
  - name: api
    tier: core
    exposure: public
    owner: team
    data_class: public
""",
            )
            _write(
                root / "templates" / "azure" / "app" / "cases.bicep",
                f"""
param arr array
param cond bool

var commonTags = {{ service: 'r2', component: 'api', tier: 'core', exposure: 'public', 'data-class': 'public', owner: 'team' }}

resource badMix 'Microsoft.App/containerApps@2024-03-01' = if (empty(arr)) {{
  name: 'bad-mix'
  tags: {{ service: 'r2', component: 'bad UPPER', tier: 'core', exposure: 'public', 'data-class': 'public', owner: 'team' }}
  identity: {{
    type: 'UserAssigned'
    userAssignedIdentities: {{ 'id-a': {{}} }}
  }}
  properties: {{
    configuration: {{
      ingress: {{
        external: true
        ipSecurityRestrictions: [
          {{ ipAddressRange: '0.0.0.0/0', action: 'Allow' }}
          {{ ipAddressRange: '10.0.0.0/8', action: 'Deny' }}
        ]
      }}
    }}
    template: {{
      containers: [
        {{ name: 'c1', image: 'acr/bad:latest' }}
      ]
    }}
  }}
}}

resource loopCond 'Microsoft.App/containerApps@2024-03-01' = [for (c, i) in arr: if (empty(c)) {{
  name: 'loop-${{i}}'
  tags: commonTags
  identity: {{
    type: 'UserAssigned'
    userAssignedIdentities: {{ 'id-b': {{}} }}
  }}
  properties: {{
    configuration: {{
      ingress: {{
        external: true
        ipSecurityRestrictions: [
          {{ ipAddressRange: '203.0.113.0/24', action: 'Allow' }}
          {{ ipAddressRange: '0.0.0.0/0', action: 'Deny' }}
        ]
      }}
    }}
    template: {{
      containers: [
        {{ name: 'c2', image: 'acr/good@{GOOD_DIGEST}' }}
      ]
    }}
  }}
}}]
""",
            )
            findings = check_bicep(root, load_manifest(mp))
            az01_fails = [f for f in findings if f.rule_id == "AZ-01" and f.status == Status.FAIL]
            az02_fails = [f for f in findings if f.rule_id == "AZ-02" and f.status == Status.FAIL]
            az03_fails = [f for f in findings if f.rule_id == "AZ-03" and f.status == Status.FAIL]
            self.assertEqual(len(az01_fails), 1, msg=str(az01_fails))
            self.assertIn("badMix", az01_fails[0].message)
            # Only badMix component tag value fails; loopCond comma-separated commonTags passes all 6 keys
            self.assertEqual(len(az02_fails), 1, msg=str(az02_fails))
            self.assertIn("bad UPPER", az02_fails[0].message)
            # Only badMix triggers AZ-03; loopCond with 0.0.0.0/0 Deny passes
            self.assertEqual(len(az03_fails), 1, msg=str(az03_fails))
            self.assertIn("badMix", az03_fails[0].message)

    def test_low2_description_cannot_spoof_deny_action(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: low2
  cloud: azure
  profile: standard
features:
  uses_static_storage: false
components:
  - name: api
    tier: core
    exposure: public
    owner: team
    data_class: public
""",
            )
            bicep_path = _write(
                root / "templates" / "azure" / "app" / "spoof.bicep",
                f"""
var commonTags = {{ service: 'low2', component: 'api', tier: 'core', exposure: 'public', 'data-class': 'public', owner: 'team' }}

resource spoofApp 'Microsoft.App/containerApps@2024-03-01' = {{
  name: 'spoof-app'
  tags: commonTags
  identity: {{
    type: 'UserAssigned'
    userAssignedIdentities: {{ 'id-a': {{}} }}
  }}
  properties: {{
    configuration: {{
      ingress: {{
        external: true
        ipSecurityRestrictions: [
          {{ ipAddressRange: '0.0.0.0/0', action: 'Allow', description: 'action: \\'Deny\\'' }}
        ]
      }}
    }}
    template: {{
      containers: [
        {{ name: 'c1', image: 'acr/good@{GOOD_DIGEST}' }}
      ]
    }}
  }}
}}
""",
            )
            self.assertIn(r"\'Deny\'", bicep_path.read_text(encoding="utf-8"))
            findings = check_bicep(root, load_manifest(mp))
            az03_fails = [f for f in findings if f.rule_id == "AZ-03" and f.status == Status.FAIL]
            self.assertEqual(len(az03_fails), 1, msg=str(az03_fails))
            self.assertIn("spoofApp", az03_fails[0].message)


if __name__ == "__main__":
    unittest.main()
