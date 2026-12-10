terraform {
    backend "azurerm" {
  resource_group_name  = "rg-tf-state"
  storage_account_name = "terraformlabs2026"
  container_name       = "tfstatelabs2"
  key                  = "group9-venus-miniapp.tfstate"
  use_azuread_auth     = true
}
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "4.81.0"
    }
  }
}

provider "azurerm" {
  features {}
}
resource "azurerm_resource_group" "venus" {
  name     = "rg-group9-venus-miniapp"
  location = "francecentral"

  tags = {
    project = "Cloud Computing"
    group   = "9"
    owner   = "Venus"
  }
}