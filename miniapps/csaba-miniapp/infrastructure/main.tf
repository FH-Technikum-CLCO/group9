locals {
  suffix      = substr(sha256(lower("${var.subscription_id}/${azurerm_resource_group.app.name}")), 0, 12)
  table_names = toset(["expenses", "budgets"])
}

resource "azurerm_resource_group" "app" {
  name     = "rg-group9-csaba-app"
  location = "francecentral"
}

resource "azapi_resource" "storage" {
  type      = "Microsoft.Storage/storageAccounts@2023-05-01"
  name      = "g9csabadata${local.suffix}"
  parent_id = azurerm_resource_group.app.id
  location  = azurerm_resource_group.app.location

  body = {
    kind = "StorageV2"
    sku  = { name = "Standard_LRS" }
    properties = {
      allowSharedKeyAccess         = false
      allowBlobPublicAccess        = false
      defaultToOAuthAuthentication = true
      minimumTlsVersion            = "TLS1_2"
      supportsHttpsTrafficOnly     = true
    }
  }

  response_export_values = ["properties.primaryEndpoints.table"]
}

data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "app" {
  name                       = "kv-g9csaba-${local.suffix}"
  resource_group_name        = azurerm_resource_group.app.name
  location                   = azurerm_resource_group.app.location
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  soft_delete_retention_days = 7
  purge_protection_enabled   = true
}

# Provision tables through ARM so the deployment only needs management-plane access.
resource "azapi_resource" "table" {
  for_each  = local.table_names
  type      = "Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01"
  name      = each.key
  parent_id = "${azapi_resource.storage.id}/tableServices/default"
  body      = { properties = {} }
}

resource "azurerm_user_assigned_identity" "app" {
  name                = "id-cloudbudget-${local.suffix}"
  resource_group_name = azurerm_resource_group.app.name
  location            = azurerm_resource_group.app.location
}

resource "azurerm_container_app_environment" "app" {
  name                = "cae-cloudbudget-${local.suffix}"
  resource_group_name = azurerm_resource_group.app.name
  location            = azurerm_resource_group.app.location

  # Stream logs on demand without provisioning a Log Analytics workspace.
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

resource "azapi_resource" "container_app" {
  count     = var.container_image == null ? 0 : 1
  type      = "Microsoft.App/containerApps@2024-03-01"
  name      = "cloudbudget-${local.suffix}"
  parent_id = azurerm_resource_group.app.id
  location  = azurerm_resource_group.app.location

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  # ARM receives a vault URI and identity reference. This resource never lists secrets.
  body = {
    properties = {
      managedEnvironmentId = azurerm_container_app_environment.app.id
      workloadProfileName  = "Consumption"
      configuration = {
        activeRevisionsMode = "Single"
        ingress = {
          external      = true
          allowInsecure = false
          targetPort    = 8000
          transport     = "auto"
        }
        secrets = [{
          name        = "flask-signing-key"
          keyVaultUrl = "${trimsuffix(azurerm_key_vault.app.vault_uri, "/")}/secrets/cloudbudget-flask"
          identity    = azurerm_user_assigned_identity.app.id
        }]
      }
      template = {
        scale = {
          minReplicas = 0
          maxReplicas = 1
        }
        containers = [{
          name  = "cloudbudget"
          image = var.container_image
          resources = {
            cpu    = 0.25
            memory = "0.5Gi"
          }
          env = [
            { name = "CLOUDBUDGET_STORAGE", value = "azure" },
            { name = "CLOUDBUDGET_DEMO", value = "0" },
            { name = "CLOUDBUDGET_TABLE_ENDPOINT", value = azapi_resource.storage.output.properties.primaryEndpoints.table },
            { name = "CLOUDBUDGET_EXPENSES_TABLE", value = azapi_resource.table["expenses"].name },
            { name = "CLOUDBUDGET_BUDGETS_TABLE", value = azapi_resource.table["budgets"].name },
            { name = "AZURE_CLIENT_ID", value = azurerm_user_assigned_identity.app.client_id },
            { name = "CLOUDBUDGET_SECRET_KEY", secretRef = "flask-signing-key" },
          ]
        }]
      }
    }
  }

  response_export_values = ["properties.configuration.ingress.fqdn"]
}
