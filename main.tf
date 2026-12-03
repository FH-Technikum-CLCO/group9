//This defines the Azure service you will deploy for the assignment.


resource "azurerm_resource_group" "demo" {
  name     = "rg-group9-lab2"
  location = var.location
}

resource "azurerm_storage_account" "demo" {
  name                     = var.storage_account_name
  resource_group_name      = azurerm_resource_group.demo.name
  location                 = azurerm_resource_group.demo.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false

  tags = {
    project = "Cloud Computing"
    group   = "9"
    lab     = "2"
  }
}


// Virtual network deployed through GitHub Actions
resource "azurerm_virtual_network" "demo" {
  name                = "vnet-group9-lab2"
  location            = azurerm_resource_group.demo.location
  resource_group_name = azurerm_resource_group.demo.name
  address_space       = ["10.0.0.0/16"]

  tags = {
    project = "Cloud Computing"
    group   = "9"
    lab     = "2"
  }
}
