terraform {
  backend "azurerm" {
    resource_group_name  = "rg-nyc-tfstate"
    storage_account_name = "andriinyctfstate"
    container_name       = "tfstate"
    key                  = "nyc-taxi-weather/terraform.tfstate"
    use_azuread_auth     = true
  }
}