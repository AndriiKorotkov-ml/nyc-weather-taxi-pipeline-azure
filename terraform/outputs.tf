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

output "vm_public_ip" {
  description = "Public ip of the Airflow VM"
  value       = azurerm_public_ip.airflow.ip_address
}

output "ssh_command" {
  description = "How to connect to VM"
  value       = "ssh -i ~/.ssh/azure_airflow azureuser@${azurerm_public_ip.airflow.ip_address}"
}