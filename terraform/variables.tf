variable "location" {
  description = "Region of azurerm"
  type        = string
  default     = "germanywestcentral"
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