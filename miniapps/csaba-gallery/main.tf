terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.81.0"
    }
  }

  backend "azurerm" {
    resource_group_name  = "rg-tf-state"
    storage_account_name = "terraformlabs2026"
    container_name       = "tfstatelabs2"
    key                  = "group9-csaba-gallery.tfstate"
    use_azuread_auth     = true
  }
}

variable "subscription_id" {
  type = string
}

provider "azurerm" {
  features {
    storage {
      data_plane_available = false
    }
  }
  subscription_id                 = var.subscription_id
  resource_provider_registrations = "none"
  storage_use_azuread             = true
}

locals {
  storage_suffix       = substr(md5(var.subscription_id), 0, 10)
  website_container_id = "${azurerm_storage_account.website.id}/blobServices/default/containers/$web"
  website_assets       = fileset(path.module, "site/**/*")
  gallery_images       = fileset(path.module, "images/**/*.jpg")
  website_content_types = {
    css = "text/css; charset=utf-8"
    js  = "text/javascript; charset=utf-8"
  }
}

resource "azurerm_resource_group" "gallery" {
  name     = "rg-group9-csaba-gallery"
  location = "francecentral"
}

resource "azurerm_storage_account" "website" {
  name                            = "g9csabaweb${local.storage_suffix}"
  resource_group_name             = azurerm_resource_group.gallery.name
  location                        = azurerm_resource_group.gallery.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
}

resource "azurerm_storage_account" "images" {
  name                            = "g9csabaimg${local.storage_suffix}"
  resource_group_name             = azurerm_resource_group.gallery.name
  location                        = azurerm_resource_group.gallery.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  allow_nested_items_to_be_public = true
  shared_access_key_enabled       = false
}

resource "azurerm_storage_container" "images" {
  name                  = "images"
  storage_account_id    = azurerm_storage_account.images.id
  container_access_type = "blob"
}

resource "azurerm_storage_account_static_website" "gallery" {
  storage_account_id = azurerm_storage_account.website.id
  index_document     = "index.html"
}

resource "azurerm_storage_blob" "index" {
  name                 = azurerm_storage_account_static_website.gallery.index_document
  storage_container_id = local.website_container_id
  type                 = "Block"
  source               = abspath("${path.module}/index.html")
  content_md5          = filemd5("${path.module}/index.html")
  content_type         = "text/html; charset=utf-8"
  cache_control        = "no-cache"

  depends_on = [azurerm_storage_blob.website_asset, azurerm_storage_blob.gallery_image]
}

resource "azurerm_storage_blob" "sample" {
  name                 = "sample.png"
  storage_container_id = azurerm_storage_container.images.id
  type                 = "Block"
  source               = abspath("${path.module}/sample.png")
  content_md5          = filemd5("${path.module}/sample.png")
  content_type         = "image/png"
}

resource "azurerm_storage_blob" "website_asset" {
  for_each = local.website_assets

  name                 = each.key
  storage_container_id = local.website_container_id
  type                 = "Block"
  source               = abspath("${path.module}/${each.key}")
  content_md5          = filemd5("${path.module}/${each.key}")
  content_type         = lookup(local.website_content_types, element(reverse(split(".", each.key)), 0), "application/octet-stream")
  cache_control        = "no-cache"

  depends_on = [azurerm_storage_account_static_website.gallery]
}

resource "azurerm_storage_blob" "gallery_image" {
  for_each = local.gallery_images

  name                 = trimprefix(each.key, "images/")
  storage_container_id = azurerm_storage_container.images.id
  type                 = "Block"
  source               = abspath("${path.module}/${each.key}")
  content_md5          = filemd5("${path.module}/${each.key}")
  content_type         = "image/jpeg"
}

output "website_url" {
  value = azurerm_storage_account.website.primary_web_endpoint
}

output "sample_image_url" {
  value = azurerm_storage_blob.sample.url
}
