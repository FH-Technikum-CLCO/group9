//This defines the variables that Terraform needs.

variable "subscription_id" {
  description = "Azure subscription ID"
  type        = string
}

variable "location" {
  description = "Azure region"
  type        = string
  default     = "francecentral"
}

variable "storage_account_name" {
  description = "Demo storage account name"
  type        = string
  default     = "stgroup9lab2026demo"
}
