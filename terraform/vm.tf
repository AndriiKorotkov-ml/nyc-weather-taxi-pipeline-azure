resource "azurerm_network_interface" "airflow" {
  name                = "nic-airflow"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.airflow.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.airflow.id
  }

  tags = {
    project = var.project
  }
}

resource "azurerm_linux_virtual_machine" "airflow" {
  name                  = "vm-airflow"
  location              = azurerm_resource_group.main.location
  resource_group_name   = azurerm_resource_group.main.name
  size                  = "Standard_B2as_v2"
  admin_username        = "azureuser"
  network_interface_ids = [azurerm_network_interface.airflow.id]

  disable_password_authentication = true
  admin_ssh_key {
    username   = "azureuser"
    public_key = file(var.ssh_public_key_path)
  }
  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = 30
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  identity {
    type = "SystemAssigned"
  }
  tags = {
    project = var.project
  }

}

resource "azurerm_role_assignment" "vm_lake" {
  scope                = azurerm_storage_container.lake.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_linux_virtual_machine.airflow.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}

moved {
  from = azurerm_role_assignment.name
  to   = azurerm_role_assignment.vm_lake
}

data "azurerm_client_config" "current" {}

resource "azurerm_role_assignment" "me_lake" {
  scope                = azurerm_storage_container.lake.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
  principal_type       = "User"
}