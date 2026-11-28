resource "azurerm_virtual_network" "main" {
  name                = "vnet-${var.project}"
  address_space       = ["10.0.0.0/16"]
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  tags = {
    project = var.project
  }
}

resource "azurerm_subnet" "airflow" {
  name                 = "snet-airflow"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.0.1.0/24"]
}

resource "azurerm_network_security_group" "airflow" {
  name                = "nsg"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  security_rule {
    name                       = "allow-ssh-from-my-ip"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = var.my_ip
    destination_address_prefix = "*"
  }

  tags = {
    project = var.project
  }
}

resource "azurerm_subnet_network_security_group_association" "airflow" {
  subnet_id                 = azurerm_subnet.airflow.id
  network_security_group_id = azurerm_network_security_group.airflow.id

}

resource "azurerm_public_ip" "airflow" {
  name                = "pip-airflow"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  allocation_method   = "Static"
  sku                 = "Standard"

  tags = {
    project = var.project
  }
}