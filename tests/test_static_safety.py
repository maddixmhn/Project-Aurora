"""Offline configuration checks. Does not initialize providers or call Azure."""
from pathlib import Path
import unittest
import hcl2
import yaml

ROOT=Path(__file__).resolve().parents[1]
TF=ROOT/"terraform"

def hcl(path):
    with path.open() as f:
        return hcl2.load(f)

def resources(path):
    return {f"{kind}.{name}": body for item in hcl(path).get("resource", []) for kind,names in item.items() for name,body in names.items()}

def val(x):
    return x[0] if isinstance(x,list) and len(x)==1 else x

class SafetyTests(unittest.TestCase):
    def test_ci_static_only_and_scope(self):
        workflow=yaml.safe_load((ROOT/".github/workflows/main.yml").read_text())
        self.assertEqual(workflow["permissions"], {"contents":"read"})
        self.assertEqual(set(workflow["jobs"]), {"security-scan"})
        scan=workflow["jobs"]["security-scan"]
        self.assertEqual(scan["permissions"], {"contents":"read","security-events":"write"})
        steps=scan["steps"]
        self.assertFalse(any("continue-on-error" in x for x in steps))
        self.assertFalse(any("terraform apply" in x.get("run","") or "terraform plan" in x.get("run","") for x in steps))
        self.assertFalse(any("secrets." in str(x) for x in steps))
        self.assertTrue(any("-backend=false" in x.get("run","") for x in steps))
        checkov=next(x for x in steps if "checkov-action" in x.get("uses",""))
        self.assertNotIn("skip_check", checkov["with"])
        upload=next(x for x in steps if "upload-sarif" in x.get("uses",""))
        self.assertIn("head.repo.full_name == github.repository", upload["if"])
        self.assertIn("hashFiles", upload["if"])
        for x in steps:
            if "uses" in x:
                self.assertRegex(x["uses"], r"@[a-f0-9]{40}$")

    def test_key_vault_stable_expiration_and_metadata(self):
        r=resources(TF/"modules/key_vault/main.tf")
        secrets=[v for k,v in r.items() if k.startswith("azurerm_key_vault_secret.")]
        self.assertEqual(len(secrets),3)
        for sec in secrets:
            self.assertEqual(val(sec["expiration_date"]), "${var.admin_secret_expiration_date}")
            self.assertTrue(val(sec["content_type"]))
            self.assertIn("timecmp", str(sec["lifecycle"]))
        root=hcl(TF/"main.tf")
        mod=next(m["key_vault"] for m in root["module"] if "key_vault" in m)
        self.assertEqual(val(mod["admin_secret_expiration_date"]), "${var.admin_secret_expiration_date}")

    def test_single_bastion_subnet_and_required_ports(self):
        r=resources(TF/"modules/bastion/main.tf")
        self.assertNotIn("azurerm_subnet.bastion",r)
        assoc=r["azurerm_subnet_network_security_group_association.bastion"]
        self.assertEqual(val(assoc["subnet_id"]), "${var.bastion_subnet_id}")
        self.assertIn("azurerm_network_security_rule.bastion_allow", str(assoc["depends_on"]))
        rules=val(hcl(TF/"modules/bastion/main.tf")["locals"][0]["bastion_rules"])
        expected={"AllowHttpsInbound":["443"],"AllowGatewayManagerInbound":["443"],"AllowBastionHostCommunication":["8080","5701"],"AllowAzureLoadBalancerInbound":["443"],"AllowSshRdpOutbound":["22","3389"],"AllowAzureCloudOutbound":["443"],"AllowBastionCommunication":["8080","5701"],"AllowHttpOutbound":["80"]}
        self.assertEqual({k:v["ports"] for k,v in rules.items()},expected)
        self.assertEqual(val(r["azurerm_network_security_rule.bastion_deny"]["access"]),"Deny")
        root=hcl(TF/"main.tf")
        self.assertEqual(len(root["moved"]),2)
        self.assertIn("module.vnet_and_subnet.azurerm_subnet.additional",str(root["moved"]))
        self.assertIn("module.vnet_and_subnet.azurerm_subnet_network_security_group_association.main",str(root["moved"]))

    def test_primary_association_preserves_ids(self):
        r=resources(TF/"modules/vnet_and_subnet/main.tf")
        assoc=r["azurerm_subnet_network_security_group_association.main"]
        self.assertEqual(val(assoc["subnet_id"]),"${azurerm_subnet.main.id}")
        self.assertEqual(val(assoc["network_security_group_id"]),"${var.primary_nsg_id}")
        self.assertNotIn("azurerm_subnet_network_security_group_association.main",resources(TF/"modules/nsg/main.tf"))
        self.assertIn("module.nsg.nsg_id",str(hcl(TF/"main.tf")["module"]))

    def test_queue_logging_sas_metadata_backup_identity(self):
        store=resources(TF/"modules/storage_account/main.tf")["azurerm_storage_account.main"]
        logging=next(x["queue_properties"] for x in store["dynamic"] if "queue_properties" in x)["content"][0]["logging"][0]
        self.assertTrue(all(val(logging[k]) is True for k in ("read","write","delete")))
        self.assertEqual(val(store["sas_policy"][0]["expiration_action"]),"Log")
        self.assertEqual(val(resources(TF/"modules/backup/main.tf")["azurerm_recovery_services_vault.main"]["identity"][0]["type"]),"SystemAssigned")

if __name__=="__main__":
    unittest.main()
