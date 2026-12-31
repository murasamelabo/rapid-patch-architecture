# 基盤：ネットワーク、エッジ（WAF）、レジストリ、監視、コンポーネントごとの実行 ID
# 版と配分は書かない。書くと、配信の制御が決めた配分を上書きしてしまう（ADR-0017）
terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 5.16" }
    random  = { source = "hashicorp/random", version = "~> 3.9" }
  }
}

provider "azurerm" {
  features {}
}

variable "service" {
  description = "システムの名前。英小文字、数字、ハイフン"
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9-]{3,20}$", var.service))
    error_message = "3〜20 文字の英小文字、数字、ハイフンで書く。"
  }
}

variable "resource_group_name" { type = string }
variable "location" { type = string }
variable "owner" { type = string }

variable "components" {
  description = "台帳タグ（I-07）のもと。どれかが欠けると失敗する"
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
  validation {
    condition     = alltrue([for c in values(var.components) : contains(["core", "aux"], c.tier) && contains(["public", "internal"], c.exposure) && c.owner != "" && c.data_class != ""])
    error_message = "tier は core か aux、exposure は public か internal とし、owner と data_class を必ず書く。"
  }
}

variable "private_registry" {
  description = "レジストリを閉じたネットワークだけに公開する（閉域プロファイル）"
  type        = bool
  default     = false
}

variable "waf_mode" {
  description = "初期値は遮断する。はじめて使うときは Detection で誤遮断を確かめてから、Prevention に変える"
  type        = string
  default     = "Prevention"
}

locals {
  tags = {
    service      = var.service
    component    = "platform"
    tier         = "core"
    exposure     = "internal"
    "data-class" = "internal"
    owner        = var.owner
  }
  public = { for k, c in var.components : k => c if c.exposure == "public" }
}

data "azurerm_resource_group" "main" {
  name = var.resource_group_name
}

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "azurerm_log_analytics_workspace" "main" {
  name                = "log-${var.service}"
  resource_group_name = var.resource_group_name
  location            = var.location
  retention_in_days   = 30
  tags                = local.tags
}

resource "azurerm_virtual_network" "main" {
  name                = "vnet-${var.service}"
  resource_group_name = var.resource_group_name
  location            = var.location
  address_space       = ["10.20.0.0/16"]
  tags                = local.tags
}

resource "azurerm_subnet" "apps" {
  name                 = "apps"
  resource_group_name  = var.resource_group_name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.20.0.0/23"]
  delegation {
    name = "apps"
    service_delegation {
      name    = "Microsoft.App/environments"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}

# 公開アクセスを閉じ、エッジからの閉じた接続だけを受ける（I-08）
resource "azurerm_container_app_environment" "main" {
  name                       = "cae-${var.service}"
  resource_group_name        = var.resource_group_name
  location                   = var.location
  infrastructure_subnet_id   = azurerm_subnet.apps.id
  public_network_access      = "Disabled"
  zone_redundancy_enabled    = true
  logs_destination           = "log-analytics"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id
  tags                       = local.tags
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

resource "azurerm_container_registry" "main" {
  name                          = "acr${replace(var.service, "-", "")}${random_string.suffix.result}"
  resource_group_name           = var.resource_group_name
  location                      = var.location
  sku                           = var.private_registry ? "Premium" : "Standard"
  admin_enabled                 = false
  anonymous_pull_enabled        = false
  public_network_access_enabled = !var.private_registry
  tags                          = local.tags
}

# コンポーネントごとに実行 ID を分ける（ADR-0050）。DB などの権限は、policy/permissions.yaml に合わせて足す
resource "azurerm_user_assigned_identity" "component" {
  for_each            = var.components
  name                = "id-${var.service}-${each.key}"
  resource_group_name = var.resource_group_name
  location            = var.location
  tags = {
    service      = var.service
    component    = each.key
    tier         = each.value.tier
    exposure     = each.value.exposure
    "data-class" = each.value.data_class
    owner        = each.value.owner
  }
}

resource "azurerm_role_assignment" "pull" {
  for_each             = var.components
  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.component[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_cdn_frontdoor_profile" "edge" {
  name                = "afd-${var.service}"
  resource_group_name = var.resource_group_name
  sku_name            = "Premium_AzureFrontDoor"
  tags                = local.tags
}

resource "azurerm_cdn_frontdoor_firewall_policy" "waf" {
  name                = "waf${replace(var.service, "-", "")}"
  resource_group_name = var.resource_group_name
  sku_name            = azurerm_cdn_frontdoor_profile.edge.sku_name
  mode                = var.waf_mode
  tags                = local.tags
  managed_rule {
    type    = "Microsoft_DefaultRuleSet"
    version = "2.1"
    action  = "Block"
  }
  managed_rule {
    type    = "Microsoft_BotManagerRuleSet"
    version = "1.1"
    action  = "Block"
  }
}

resource "azurerm_cdn_frontdoor_endpoint" "main" {
  name                     = "${var.service}-${random_string.suffix.result}"
  cdn_frontdoor_profile_id = azurerm_cdn_frontdoor_profile.edge.id
  tags                     = local.tags
}

resource "azurerm_cdn_frontdoor_origin_group" "component" {
  for_each                 = local.public
  name                     = each.key
  cdn_frontdoor_profile_id = azurerm_cdn_frontdoor_profile.edge.id
  load_balancing {}
  health_probe {
    path                = "/health"
    protocol            = "Https"
    request_type        = "GET"
    interval_in_seconds = 30
  }
}

resource "azurerm_cdn_frontdoor_origin" "component" {
  for_each                       = local.public
  name                           = each.key
  cdn_frontdoor_origin_group_id  = azurerm_cdn_frontdoor_origin_group.component[each.key].id
  enabled                        = true
  host_name                      = "${each.key}.${azurerm_container_app_environment.main.default_domain}"
  origin_host_header             = "${each.key}.${azurerm_container_app_environment.main.default_domain}"
  certificate_name_check_enabled = true
  # 接続の要求は、環境の側で 1 度だけ承認する
  private_link {
    private_link_target_id = azurerm_container_app_environment.main.id
    target_type            = "managedEnvironments"
    location               = var.location
    request_message        = "Front Door"
  }
}

resource "azurerm_cdn_frontdoor_route" "component" {
  for_each                      = local.public
  name                          = each.key
  cdn_frontdoor_endpoint_id     = azurerm_cdn_frontdoor_endpoint.main.id
  cdn_frontdoor_origin_group_id = azurerm_cdn_frontdoor_origin_group.component[each.key].id
  cdn_frontdoor_origin_ids      = [azurerm_cdn_frontdoor_origin.component[each.key].id]
  patterns_to_match             = coalesce(each.value.paths, ["/api/${each.key}/*"])
  supported_protocols           = ["Https"]
  forwarding_protocol           = "HttpsOnly"
  https_redirect_enabled        = false
  link_to_default_domain        = true
}

resource "azurerm_cdn_frontdoor_security_policy" "waf" {
  name                     = "waf"
  cdn_frontdoor_profile_id = azurerm_cdn_frontdoor_profile.edge.id
  security_policies {
    firewall {
      cdn_frontdoor_firewall_policy_id = azurerm_cdn_frontdoor_firewall_policy.waf.id
      association {
        patterns_to_match = ["/*"]
        domain {
          cdn_frontdoor_domain_id = azurerm_cdn_frontdoor_endpoint.main.id
        }
      }
    }
  }
}

output "environment_id" { value = azurerm_container_app_environment.main.id }
output "registry_server" { value = azurerm_container_registry.main.login_server }
output "edge_host" { value = azurerm_cdn_frontdoor_endpoint.main.host_name }
