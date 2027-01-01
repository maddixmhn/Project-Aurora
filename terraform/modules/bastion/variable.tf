variable "bastion_name" {
  description = "The name of the Azure Bastion host"
  type        = string
}

variable "location" {
  description = "The Azure region"
  type        = string
}

variable "resource_group_name" {
  description = "The resource group name"
  type        = string
}

variable "bastion_subnet_id" {
  description = "ID of the single AzureBastionSubnet managed by the calling VNet module"
  type        = string
}

variable "bastion_pip_name" {
  description = "The name of the Bastion public IP"
  type        = string
  default     = "bastion-pip"
}

variable "bastion_sku" {
  description = "The SKU of the Bastion host"
  type        = string
  default     = "Standard"
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
