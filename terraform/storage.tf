resource "azurerm_resource_group" "main" {
  name     = "rg-${var.project}"
  location = var.location
  tags = {
    project = var.project
  }
}

resource "azurerm_storage_account" "lake" {
  name                            = "andriinyctaxilake"
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_kind                    = "StorageV2"
  account_replication_type        = "LRS"
  is_hns_enabled                  = true
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags = {
    project = var.project
  }
}

resource "azurerm_storage_container" "lake" {
  name                  = "lake"
  storage_account_id    = azurerm_storage_account.lake.id
  container_access_type = "private"

}