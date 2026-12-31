// 新旧の版を同時に動かせない部分では、先に旧版を止めてから、このファイルを適用する。配分が 0% でも、新版は起動するためである
// アプリの版。イメージはダイジェストで受け取り、配分は配信の制御から受け取る（I-06、ADR-0017）
import { component } from '../types.bicep'

param service string
param location string = resourceGroup().location
param environmentName string
param registryServer string
param components component[]
@description('コンポーネントの名前と、イメージのダイジェスト。例: { "booking-api": "<REGISTRY>/booking-api@sha256:<64 桁>" }')
param images { *: string }
@description('稼働中の配分。配信の制御が、いまの値を渡す。空なら、新しい版に 100% を向ける（初回だけ）')
param traffic { *: { revisionName: string, weight: int }[] } = {}
@minValue(1)
param minReplicas int = 2
param maxReplicas int = 10

// ダイジェストのない指定は、ここで失敗させる（I-06）
var untagged = filter(components, c => length(split(images[?c.name] ?? '', '@sha256:')) != 2 || length(last(split(images[?c.name] ?? '', '@sha256:'))) != 64)
var checked = empty(untagged) ? images : fail('ダイジェストで指定していないコンポーネントがある: ${join(map(untagged, c => c.name), ', ')}')

resource environment 'Microsoft.App/managedEnvironments@2025-07-01' existing = {
  name: environmentName
}

resource identities 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = [for c in components: {
  name: 'id-${service}-${c.name}'
}]

resource apps 'Microsoft.App/containerApps@2025-07-01' = [for (c, i) in components: {
  name: c.name
  location: location
  tags: {
    service: service
    component: c.name
    tier: c.tier
    exposure: c.exposure
    'data-class': c.dataClass
    owner: c.owner
  }
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identities[i].id}': {} } }
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Multiple'
      registries: [{ server: registryServer, identity: identities[i].id }]
      ingress: {
        // 環境の公開アクセスを閉じているので、届くのはエッジからの閉じた接続だけである
        external: c.exposure == 'public'
        targetPort: 8080
        allowInsecure: false
        traffic: traffic[?c.name] ?? [{ latestRevision: true, weight: 100 }]
      }
    }
    template: {
      terminationGracePeriodSeconds: 30
      containers: [
        {
          name: c.name
          image: checked[c.name]
          resources: { cpu: json('0.5'), memory: '1Gi' }
          probes: [
            { type: 'Startup', httpGet: { path: '/health', port: 8080 }, periodSeconds: 1, failureThreshold: 30 }
            { type: 'Readiness', httpGet: { path: '/health', port: 8080 }, periodSeconds: 5 }
          ]
        }
      ]
      scale: { minReplicas: c.?replicas ?? minReplicas, maxReplicas: c.?replicas ?? maxReplicas }
    }
  }
}]
