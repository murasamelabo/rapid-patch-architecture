# 新旧の版を同時に動かせない部分では、先に旧版を止めてから、このファイルを適用する。配分が 0% でも、新版は起動するためである
# アプリの版。イメージはダイジェストで受け取り、配分は配信の制御から受け取る（I-06、ADR-0017）
terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 5.16" }
  }
}

provider "azurerm" {
  features {}
}

variable "service" { type = string }
variable "resource_group_name" { type = string }
variable "environment_id" { type = string }
variable "registry_server" { type = string }

variable "components" {
  description = "台帳タグ（I-07）のもと。基盤と同じ値を渡す"
  type = map(object({
    tier       = string
    exposure   = string
    owner      = string
    data_class = string
    # 外から届く URL のパス。書かなければ /api/<名前>/*
    paths = optional(list(string))
    # 台数を固定する。1 台でしか動かせない部分では 1 とする
    replicas = optional(number)
  }))
}

variable "images" {
  description = "コンポーネントの名前と、イメージのダイジェスト"
  type        = map(string)
  validation {
    condition     = alltrue([for i in values(var.images) : can(regex("@sha256:[0-9a-f]{64}$", i))])
    error_message = "イメージは、タグではなく @sha256: のダイジェストで指定する（I-06）。"
  }
}

variable "traffic" {
  description = "稼働中の配分。配信の制御が、いまの値を渡す。空なら、新しい版に 100% を向ける（初回だけ）"
  type        = map(list(object({ revision_suffix = string, percentage = number })))
  default     = {}
}

variable "min_replicas" {
  type    = number
  default = 2
}

variable "max_replicas" {
  type    = number
  default = 10
}

data "azurerm_user_assigned_identity" "component" {
  for_each            = var.components
  name                = "id-${var.service}-${each.key}"
  resource_group_name = var.resource_group_name
}

resource "azurerm_container_app" "component" {
  for_each                     = var.components
  name                         = each.key
  resource_group_name          = var.resource_group_name
  container_app_environment_id = var.environment_id
  revision_mode                = "Multiple"
  workload_profile_name        = "Consumption"
  tags = {
    service      = var.service
    component    = each.key
    tier         = each.value.tier
    exposure     = each.value.exposure
    "data-class" = each.value.data_class
    owner        = each.value.owner
  }

  identity {
    type         = "UserAssigned"
    identity_ids = [data.azurerm_user_assigned_identity.component[each.key].id]
  }

  registry {
    server   = var.registry_server
    identity = data.azurerm_user_assigned_identity.component[each.key].id
  }

  ingress {
    # 環境の公開アクセスを閉じているので、届くのはエッジからの閉じた接続だけである
    external_enabled           = each.value.exposure == "public"
    target_port                = 8080
    allow_insecure_connections = false
    dynamic "traffic_weight" {
      for_each = lookup(var.traffic, each.key, [{ revision_suffix = null, percentage = 100 }])
      content {
        latest_revision = traffic_weight.value.revision_suffix == null
        revision_suffix = traffic_weight.value.revision_suffix
        percentage      = traffic_weight.value.percentage
      }
    }
  }

  template {
    min_replicas                     = coalesce(each.value.replicas, var.min_replicas)
    max_replicas                     = coalesce(each.value.replicas, var.max_replicas)
    termination_grace_period_seconds = 30
    container {
      name   = each.key
      image  = var.images[each.key]
      cpu    = 0.5
      memory = "1Gi"
      startup_probe {
        transport               = "HTTP"
        path                    = "/health"
        port                    = 8080
        interval_seconds        = 1
        failure_count_threshold = 30
      }
      readiness_probe {
        transport        = "HTTP"
        path             = "/health"
        port             = 8080
        interval_seconds = 5
      }
    }
  }
}
