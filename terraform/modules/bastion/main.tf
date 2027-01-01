resource "azurerm_public_ip" "bastion" {
  name                = var.bastion_pip_name
  location            = var.location
  resource_group_name = var.resource_group_name
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = var.tags
}

resource "azurerm_bastion_host" "main" {
  name                = var.bastion_name
  location            = var.location
  resource_group_name = var.resource_group_name
  sku                 = var.bastion_sku

  ip_configuration {
    name                 = "bastion-ip-config"
    subnet_id            = var.bastion_subnet_id
    public_ip_address_id = azurerm_public_ip.bastion.id
  }

  tags = var.tags

  depends_on = [azurerm_subnet_network_security_group_association.bastion]
}


# Microsoft-required Bastion subnet rules. Never reuse the application NSG here.
# https://learn.microsoft.com/azure/bastion/bastion-nsg
locals {
  bastion_rules = {
    AllowHttpsInbound             = { priority = 100, direction = "Inbound", source = "Internet", destination = "*", ports = ["443"] }
    AllowGatewayManagerInbound    = { priority = 110, direction = "Inbound", source = "GatewayManager", destination = "*", ports = ["443"] }
    AllowBastionHostCommunication = { priority = 120, direction = "Inbound", source = "VirtualNetwork", destination = "VirtualNetwork", ports = ["8080", "5701"] }
    AllowAzureLoadBalancerInbound = { priority = 130, direction = "Inbound", source = "AzureLoadBalancer", destination = "*", ports = ["443"] }
    AllowSshRdpOutbound           = { priority = 100, direction = "Outbound", source = "*", destination = "VirtualNetwork", ports = ["22", "3389"] }
    AllowAzureCloudOutbound       = { priority = 110, direction = "Outbound", source = "*", destination = "AzureCloud", ports = ["443"] }
    AllowBastionCommunication     = { priority = 120, direction = "Outbound", source = "VirtualNetwork", destination = "VirtualNetwork", ports = ["8080", "5701"] }
    AllowHttpOutbound             = { priority = 130, direction = "Outbound", source = "*", destination = "Internet", ports = ["80"] }
  }
}

resource "azurerm_network_security_group" "bastion" {
  name                = "${var.bastion_name}-nsg"
  location            = var.location
  resource_group_name = var.resource_group_name
  tags                = var.tags
}

resource "azurerm_network_security_rule" "bastion_allow" {
  for_each                    = local.bastion_rules
  name                        = each.key
  priority                    = each.value.priority
  direction                   = each.value.direction
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_ranges     = each.value.ports
  source_address_prefix       = each.value.source
  destination_address_prefix  = each.value.destination
  resource_group_name         = var.resource_group_name
  network_security_group_name = azurerm_network_security_group.bastion.name
}

resource "azurerm_network_security_rule" "bastion_deny" {
  for_each                    = toset(["Inbound", "Outbound"])
  name                        = "DenyOther${each.key}"
  priority                    = 4000
  direction                   = each.key
  access                      = "Deny"
  protocol                    = "*"
  source_port_range           = "*"
  destination_port_range      = "*"
  source_address_prefix       = "*"
  destination_address_prefix  = "*"
  resource_group_name         = var.resource_group_name
  network_security_group_name = azurerm_network_security_group.bastion.name
}

resource "azurerm_subnet_network_security_group_association" "bastion" {
  subnet_id                 = var.bastion_subnet_id
  network_security_group_id = azurerm_network_security_group.bastion.id

  # Azure rejects Bastion NSGs that do not yet contain all required rules.
  depends_on = [azurerm_network_security_rule.bastion_allow, azurerm_network_security_rule.bastion_deny]
}
