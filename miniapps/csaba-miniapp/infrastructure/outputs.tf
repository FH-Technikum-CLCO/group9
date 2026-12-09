output "website_url" {
  description = "Public HTTPS URL once the Container App exists."
  value       = var.container_image == null ? null : "https://${azapi_resource.container_app[0].output.properties.configuration.ingress.fqdn}"
}

output "container_app_name" {
  description = "CloudBudget Container App name once deployed."
  value       = one(azapi_resource.container_app[*].name)
}

output "container_app_environment_name" {
  description = "CloudBudget Consumption environment name."
  value       = azurerm_container_app_environment.app.name
}

output "resource_group_name" {
  description = "CloudBudget resource group name."
  value       = azurerm_resource_group.app.name
}

output "key_vault_name" {
  description = "Name of the CloudBudget Key Vault."
  value       = azurerm_key_vault.app.name
}

output "storage_account_name" {
  description = "Name of the application data storage account."
  value       = azapi_resource.storage.name
}

output "managed_identity_name" {
  description = "Name of the CloudBudget user-assigned identity."
  value       = azurerm_user_assigned_identity.app.name
}

output "managed_identity_principal_id" {
  description = "Object ID of the CloudBudget identity used for RBAC assignments."
  value       = azurerm_user_assigned_identity.app.principal_id
}

output "managed_identity_client_id" {
  description = "Client ID of the CloudBudget identity used by the Azure SDK."
  value       = azurerm_user_assigned_identity.app.client_id
}
