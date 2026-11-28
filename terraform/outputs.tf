output "resource_group_name" {
  description = "Main resource group"
  value       = azurerm_resource_group.main.name
}

output "storage_account_name" {
  description = "ADLS Gen2 Account for lake"
  value       = azurerm_storage_account.lake.name
}

output "lake_abfss_root" {
  description = "Root path of the lake for Databricks"
  value       = "abfss://${azurerm_storage_container.lake.name}@${azurerm_storage_account.lake.name}.dfs.core.windows.net/"
}