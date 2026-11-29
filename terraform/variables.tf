variable "location" {
  description = "Region of azurerm"
  type        = string
  default     = "norwayeast"
}
variable "project" {
  description = "project name"
  type        = string
  default     = "nyc-taxi-weather"
}
variable "my_ip" {
  description = "Public  IP for SSH access"
  type        = string
}

variable "ssh_public_key_path" {
  description = "Path to SSH public key for the Airflow VM"
  type        = string
  default     = "~/.ssh/azure_airflow.pub"
}