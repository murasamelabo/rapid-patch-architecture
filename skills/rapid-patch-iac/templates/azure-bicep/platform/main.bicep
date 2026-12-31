// 基盤：ネットワーク、エッジ（WAF）、レジストリ、監視、コンポーネントごとの実行 ID
// 版と配分は書かない。書くと、配信の制御が決めた配分を上書きしてしまう（ADR-0017）
import { component } from '../types.bicep'

@description('システムの名前。英小文字、数字、ハイフン')
@minLength(3)
@maxLength(20)
param service string
param location string = resourceGroup().location
param owner string
param components component[]
@description('レジストリを閉じたネットワークだけに公開する（閉域プロファイル）')
param privateRegistry bool = false
@description('初期値は遮断する。はじめて使うときは Detection で誤遮断を確かめてから、Prevention に変える')
param wafMode 'Detection' | 'Prevention' = 'Prevention'

var suffix = uniqueString(resourceGroup().id, service)
var tags = {
  service: service
  component: 'platform'
  tier: 'core'
  exposure: 'internal'
  'data-class': 'internal'
  owner: owner
}
var publicComponents = filter(components, c => c.exposure == 'public')
var acrPull = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${service}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource network 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'vnet-${service}'
  location: location
  tags: tags
  properties: {
    addressSpace: { addressPrefixes: ['10.20.0.0/16'] }
    subnets: [
      {
        name: 'apps'
        properties: {
          addressPrefix: '10.20.0.0/23'
          delegations: [{ name: 'apps', properties: { serviceName: 'Microsoft.App/environments' } }]
        }
      }
      { name: 'private-endpoints', properties: { addressPrefix: '10.20.2.0/24' } }
    ]
  }
}

// 公開アクセスを閉じ、エッジからの閉じた接続だけを受ける（I-08）
resource environment 'Microsoft.App/managedEnvironments@2025-07-01' = {
  name: 'cae-${service}'
  location: location
  tags: tags
  properties: {
    publicNetworkAccess: 'Disabled'
    zoneRedundant: true
    vnetConfiguration: {
      infrastructureSubnetId: network.properties.subnets[0].id
      internal: false
    }
    workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]
    appLogsConfiguration: { destination: 'azure-monitor' }
  }
}

resource environmentLogs 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: environment
  properties: {
    workspaceId: logs.id
    logs: [{ categoryGroup: 'allLogs', enabled: true }]
  }
}

resource registry 'Microsoft.ContainerRegistry/registries@2025-11-01' = {
  name: 'acr${replace(service, '-', '')}${take(suffix, 6)}'
  location: location
  tags: tags
  sku: { name: privateRegistry ? 'Premium' : 'Standard' }
  properties: {
    adminUserEnabled: false
    anonymousPullEnabled: false
    publicNetworkAccess: privateRegistry ? 'Disabled' : 'Enabled'
  }
}

// コンポーネントごとに実行 ID を分ける（ADR-0050）。DB などの権限は、policy/permissions.yaml に合わせて足す
resource identities 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = [for c in components: {
  name: 'id-${service}-${c.name}'
  location: location
  tags: union(tags, { component: c.name, tier: c.tier, exposure: c.exposure, 'data-class': c.dataClass, owner: c.owner })
}]

resource pull 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for (c, i) in components: {
  name: guid(registry.id, c.name, acrPull)
  scope: registry
  properties: {
    roleDefinitionId: acrPull
    principalId: identities[i].properties.principalId
    principalType: 'ServicePrincipal'
  }
}]

resource waf 'Microsoft.Network/FrontDoorWebApplicationFirewallPolicies@2024-02-01' = {
  name: 'waf${replace(service, '-', '')}'
  location: 'Global'
  tags: tags
  sku: { name: 'Premium_AzureFrontDoor' }
  properties: {
    policySettings: { enabledState: 'Enabled', mode: wafMode, requestBodyCheck: 'Enabled' }
    managedRules: {
      managedRuleSets: [
        { ruleSetType: 'Microsoft_DefaultRuleSet', ruleSetVersion: '2.1', ruleSetAction: 'Block' }
        { ruleSetType: 'Microsoft_BotManagerRuleSet', ruleSetVersion: '1.1' }
      ]
    }
  }
}

resource edge 'Microsoft.Cdn/profiles@2024-02-01' = {
  name: 'afd-${service}'
  location: 'Global'
  tags: tags
  sku: { name: 'Premium_AzureFrontDoor' }
}

resource endpoint 'Microsoft.Cdn/profiles/afdEndpoints@2024-02-01' = {
  parent: edge
  name: '${service}-${take(suffix, 6)}'
  location: 'Global'
  properties: { enabledState: 'Enabled' }
}

resource originGroups 'Microsoft.Cdn/profiles/originGroups@2024-02-01' = [for c in publicComponents: {
  parent: edge
  name: c.name
  properties: {
    loadBalancingSettings: { sampleSize: 4, successfulSamplesRequired: 3 }
    healthProbeSettings: { probePath: '/health', probeProtocol: 'Https', probeRequestType: 'GET', probeIntervalInSeconds: 30 }
  }
}]

resource origins 'Microsoft.Cdn/profiles/originGroups/origins@2024-02-01' = [for (c, i) in publicComponents: {
  parent: originGroups[i]
  name: c.name
  properties: {
    hostName: '${c.name}.${environment.properties.defaultDomain}'
    originHostHeader: '${c.name}.${environment.properties.defaultDomain}'
    httpsPort: 443
    // 接続の要求は、環境の側で 1 度だけ承認する
    sharedPrivateLinkResource: {
      privateLink: { id: environment.id }
      groupId: 'managedEnvironments'
      privateLinkLocation: location
      requestMessage: 'Front Door'
    }
  }
}]

resource routes 'Microsoft.Cdn/profiles/afdEndpoints/routes@2024-02-01' = [for (c, i) in publicComponents: {
  parent: endpoint
  name: c.name
  dependsOn: [origins[i]]
  properties: {
    originGroup: { id: originGroups[i].id }
    patternsToMatch: c.?paths ?? ['/api/${c.name}/*']
    supportedProtocols: ['Https']
    forwardingProtocol: 'HttpsOnly'
    httpsRedirect: 'Disabled'
    linkToDefaultDomain: 'Enabled'
  }
}]

resource protection 'Microsoft.Cdn/profiles/securityPolicies@2024-02-01' = {
  parent: edge
  name: 'waf'
  properties: {
    parameters: {
      type: 'WebApplicationFirewall'
      wafPolicy: { id: waf.id }
      associations: [{ domains: [{ id: endpoint.id }], patternsToMatch: ['/*'] }]
    }
  }
}

output environmentName string = environment.name
output registryServer string = registry.properties.loginServer
output edgeHost string = endpoint.properties.hostName
