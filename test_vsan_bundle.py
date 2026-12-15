#!/usr/bin/python3
"""Tests for vsan_bundle.py.

Intent: read one bundle, or a folder of them, and report per host the ESXi
release, storage controllers and vSAN disks; a missing file leaves fields
unknown instead of crashing.

Fixtures:
  fixtures/esx65-raid  trimmed from a real ESXi 6.5 U1 bundle; host name,
                       serial numbers, WWNs and UUIDs replaced.
  fixtures/nvme        assembled from separate readings: device and path blocks
                       from virten.net/2022/10/new-esxcli-commands-in-vsphere-8-0,
                       the lspci entry from williamlam.com/2021/07 (community
                       NVMe driver comments), and a vdq entry in the 6.5
                       bundle's format naming that device.
  *.txt in this folder the three sample files, placed under their bundle names.
"""
import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import vsan_bundle

HERE = os.path.dirname(os.path.abspath(__file__))
ESX65 = os.path.join(HERE, "fixtures", "esx65-raid")
NVME = os.path.join(HERE, "fixtures", "nvme")
SAMPLES = ("localcli_vsan-debug-controller-list.txt",
           "localcli_vsan-debug-disk-list.txt",
           "vdq_-q--H.txt")
HDD = "naa.5000c50000000001"
SSD = "naa.55cd2e4000000001"


class TempDirTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = temp.name

    def bundle(self, name, source=None, files=()):
        """A bundle folder holding a fixture's files, or only the named ones."""
        path = os.path.join(self.temp, name)
        os.makedirs(os.path.join(path, "commands"))
        for filename in files:
            shutil.copy(os.path.join(source, filename), os.path.join(path, "commands"))
        return path


class TestBundleWithoutVsanDebugFiles(unittest.TestCase):
    """ESXi 6.5 bundles have no `vsan debug` listings."""

    @classmethod
    def setUpClass(cls):
        cls.host, = vsan_bundle.read_bundles(ESX65)
        cls.controllers = {c.name: c for c in cls.host.controllers}
        cls.disks = {d.name: d for d in cls.host.disks}

    def test_host_and_release(self):
        self.assertEqual(self.host.name, "esx01.example.com")
        self.assertEqual(self.host.release, "ESXi 6.5 U1")

    def test_every_listed_adapter_is_a_controller(self):
        self.assertEqual(sorted(self.controllers), ["vmhba0", "vmhba1", "vmhba2", "vmhba32"])

    def test_raid_controller_has_what_the_hcl_check_needs(self):
        raid = self.controllers["vmhba0"]
        self.assertEqual(raid.display_name, "Avago (LSI) PERC H730 Mini")
        self.assertIs(raid.used_by_vsan, True)
        # Subsystem IDs and firmware come from the health log, split across two lines.
        self.assertEqual(raid.pci_id, "1000/005d/1028/1f49")
        self.assertEqual(raid.driver_name, "lsi_mr3")
        self.assertEqual(raid.driver_version, "7.703.18.00-1OEM.650.0.0.4598673")
        self.assertEqual(raid.firmware, "25.5.4.0006")

    def test_adapter_the_health_log_skips_has_no_subsystem_ids(self):
        ahci = self.controllers["vmhba1"]
        self.assertEqual((ahci.vid, ahci.did), ("8086", "8d62"))
        self.assertIsNone(ahci.pci_id)
        self.assertIsNone(ahci.firmware)
        self.assertIs(ahci.used_by_vsan, False)

    def test_usb_adapter_without_pci_address_has_no_pci_ids(self):
        usb = self.controllers["vmhba32"]
        self.assertEqual(usb.driver_name, "vmkusb")
        self.assertIsNone(usb.vid)

    def test_only_vsan_disks_are_listed(self):
        # The fixture's USB boot device is "Ineligible for use by VSAN".
        self.assertEqual(sorted(self.disks), [HDD, SSD])

    def test_disk_facts(self):
        hdd, ssd = self.disks[HDD], self.disks[SSD]
        self.assertEqual((hdd.vendor, hdd.model, hdd.revision), ("SEAGATE", "ST1200MM0088", "TT31"))
        self.assertEqual((hdd.ssd, hdd.tier, hdd.size_mib), (False, "capacity", 1144641))
        self.assertEqual((ssd.vendor, ssd.model, ssd.revision), ("ATA", "INTEL SSDSC2BX80", "DL2D"))
        self.assertEqual((ssd.ssd, ssd.tier, ssd.size_mib), (True, "cache", 763097))
        self.assertEqual(ssd.adapter, "vmhba0")
        # Only NVMe disks are PCI devices of their own.
        self.assertIsNone(ssd.vid)


class TestSampleFiles(TempDirTest):
    """Bundles that carry the `vsan debug` listings, using the repository's samples."""

    def setUp(self):
        super().setUp()
        self.host = vsan_bundle.read_host(self.bundle("sample", HERE, SAMPLES))

    def test_controller_list(self):
        self.assertEqual(
            [c.name for c in self.host.controllers],
            ["vmhba0", "vmhba1", "vmhba2", "vmhba3", "vmhba64", "vmhba0", "vmhba1", "vmhba32"])
        raid = self.host.controllers[6]
        self.assertEqual(raid.display_name,
                         "Broadcom Cisco 12G Modular Raid Controller with 2GB cache")
        self.assertIs(raid.used_by_vsan, True)
        self.assertEqual(raid.pci_id, "1000/0014/1137/020e")
        self.assertEqual(raid.driver_name, "lsi_mr3")
        self.assertEqual(raid.driver_version, "7.719.02.00-1OEM.700.1.0.15843807")

    def test_firmware_error_line_is_unknown(self):
        self.assertEqual({c.firmware for c in self.host.controllers}, {None})

    def test_empty_values_are_unknown(self):
        usb = self.host.controllers[7]
        self.assertIsNone(usb.display_name)
        self.assertIsNone(usb.pci_id)

    def test_disks_from_both_listings(self):
        disks = {d.name: d for d in self.host.disks}
        # One from the debug disk list, six "In-use" from vdq; its t10 device is ineligible.
        self.assertEqual(len(disks), 7)
        listed = disks["naa.55cd2e404c2105aa"]
        self.assertEqual((listed.model, listed.ssd, listed.tier),
                         ("INTEL SSDSC2BB80", True, "capacity"))
        cache = disks["naa.55cd2e41531a3866"]
        self.assertEqual((cache.ssd, cache.tier, cache.size_mib), (True, "cache", 915715))

    def test_device_list_missing_leaves_device_fields_unknown(self):
        for disk in self.host.disks:
            self.assertIsNone(disk.vendor)
            self.assertIsNone(disk.revision)
            self.assertIsNone(disk.adapter)


class TestNvme(unittest.TestCase):
    def test_disk_takes_its_adapters_pci_ids(self):
        host, = vsan_bundle.read_bundles(NVME)
        disk, = host.disks
        self.assertEqual((disk.vendor, disk.model, disk.adapter),
                         ("NVMe", "INTEL MEMPEK1W01", "vmhba1"))
        self.assertEqual((disk.vid, disk.did), ("126f", "2262"))


class TestMissingFiles(TempDirTest):
    def test_bundle_with_nothing_in_it(self):
        host = vsan_bundle.read_host(self.bundle("empty"))
        self.assertEqual(host.name, "empty")
        self.assertIsNone(host.release)
        self.assertEqual((host.controllers, host.disks), ([], []))

    def test_without_the_health_log_subsystem_ids_are_unknown(self):
        path = os.path.join(self.temp, "nolog")
        shutil.copytree(os.path.join(ESX65, "commands"), os.path.join(path, "commands"))
        raid = vsan_bundle.read_host(path).controllers[0]
        self.assertEqual((raid.name, raid.vid, raid.did), ("vmhba0", "1000", "005d"))
        self.assertIsNone(raid.pci_id)
        self.assertIsNone(raid.firmware)

    def test_without_the_path_list_vsan_use_is_unknown(self):
        path = os.path.join(self.temp, "nopaths")
        shutil.copytree(ESX65, path)
        os.remove(os.path.join(path, "commands", "localcli_storage-core-path-list.txt"))
        host = vsan_bundle.read_host(path)
        self.assertEqual({c.used_by_vsan for c in host.controllers}, {None})


class TestRelease(unittest.TestCase):
    """all.json names releases 'ESXi 7.0 U3', and a first release by its bare version."""

    def test_update(self):
        self.assertEqual(vsan_bundle.parse_release(
            "VMware ESXi 7.0.3 build-19193900\nVMware ESXi 7.0 Update 3\n"), "ESXi 7.0 U3")

    def test_ga(self):
        self.assertEqual(vsan_bundle.parse_release(
            "VMware ESXi 8.0.0 build-20513097\nVMware ESXi 8.0 GA\n"), "ESXi 8.0")

    def test_no_release_line(self):
        self.assertIsNone(vsan_bundle.parse_release(""))


class TestFolderAndCommandLine(TempDirTest):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = vsan_bundle.main(list(argv))
        return status, out.getvalue(), err.getvalue()

    def test_folder_holding_several_bundles(self):
        shutil.copytree(ESX65, os.path.join(self.temp, "a"))
        shutil.copytree(NVME, os.path.join(self.temp, "b"))
        os.mkdir(os.path.join(self.temp, "not-a-bundle"))
        hosts = vsan_bundle.read_bundles(self.temp)
        self.assertEqual([h.name for h in hosts], ["esx01.example.com", "b"])

    def test_prints_every_controller_and_disk(self):
        status, out, _ = self.run_main(ESX65)
        self.assertEqual(status, 0)
        for text in ("ESXi 6.5 U1", "vmhba0", "vmhba1", "vmhba2", "vmhba32",
                     "1000/005d/1028/1f49", "8086/8d62/?/?", HDD, SSD):
            self.assertIn(text, out)

    def test_folder_without_a_bundle_fails(self):
        status, out, err = self.run_main(os.path.join(self.temp, "missing"))
        self.assertEqual((status, out), (1, ""))
        self.assertIn("No vm-support bundle", err)


HCL_SMALL = os.path.join(HERE, "fixtures", "hcl-small.json")
PERC_LINKS = ["https://compatibilityguide.broadcom.com/detail?program=vsanio&productId=34859&persona=live",
              "https://compatibilityguide.broadcom.com/detail?program=vsanio&productId=40001&persona=live"]


def fake_model_lookup(data, disk, dev_type):
    """Stands in for the VST-003/VST-004 matchers: model is a prefix of productid."""
    model = (disk.model or "").strip().upper()
    return [e for e in data["data"][dev_type]
            if model and str(e.get("productid", "")).upper().startswith(model)]


class TestHclCheck(TempDirTest):
    """VST-005: with --all-json, controllers and disks are checked against all.json."""

    @classmethod
    def setUpClass(cls):
        cls.hcl = vsan_bundle.load_hcl(HCL_SMALL)
        cls.esx65, = vsan_bundle.read_bundles(ESX65)
        cls.nvme, = vsan_bundle.read_bundles(NVME)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = vsan_bundle.main(list(argv))
        return status, out.getvalue(), err.getvalue()

    def test_controller_with_full_pci_id_gets_every_link(self):
        raid = next(c for c in self.esx65.controllers if c.name == "vmhba0")
        result = vsan_bundle.check_controller(self.hcl, raid)
        self.assertEqual(result.status, "found")
        self.assertEqual(result.links, PERC_LINKS)

    def test_controller_with_unknown_subsystem_ids_cannot_be_checked(self):
        ahci = next(c for c in self.esx65.controllers if c.name == "vmhba1")
        result = vsan_bundle.check_controller(self.hcl, ahci)
        self.assertEqual(result.status, "cannot check")
        self.assertIn("subsystem", result.detail)

    def test_controller_without_pci_id_cannot_be_checked(self):
        usb = next(c for c in self.esx65.controllers if c.name == "vmhba32")
        self.assertEqual(vsan_bundle.check_controller(self.hcl, usb).status, "cannot check")

    def test_question_marks_count_as_unknown_ids(self):
        partial = vsan_bundle.Controller("vmhba8", vid="8086", did="8d62", svid="?", ssid="?")
        self.assertEqual(vsan_bundle.check_controller(self.hcl, partial).status, "cannot check")

    def test_full_pci_id_not_in_hcl_is_no_match(self):
        other = vsan_bundle.Controller("vmhba9", vid="1000", did="005d", svid="1028", ssid="0000")
        self.assertEqual(vsan_bundle.check_controller(self.hcl, other).status, "no match")

    def test_nvme_disk_with_unknown_subsystem_ids_cannot_be_checked(self):
        disk, = self.nvme.disks
        result = vsan_bundle.check_disk(self.hcl, disk, fake_model_lookup)
        self.assertEqual(result.status, "cannot check")
        self.assertIn("subsystem", result.detail)

    def test_nvme_disk_with_full_pci_id_is_matched_in_ssd_list(self):
        disk = vsan_bundle.Disk("t10.NVMe____X", vendor="NVMe",
                                vid="8086", did="0953", svid="1590", ssid="00ba")
        result = vsan_bundle.check_disk(self.hcl, disk)
        self.assertEqual(result.status, "found")
        self.assertEqual(result.links, [
            "https://compatibilityguide.broadcom.com/detail?program=ssd&productId=40250&persona=live"])

    def test_nic_is_matched_by_pci_id(self):
        nic = vsan_bundle.Controller("vmnic0", vid="15b3", did="101f", svid="15b3", ssid="0014")
        self.assertEqual(vsan_bundle.check_nic(self.hcl, nic).links, [
            "https://compatibilityguide.broadcom.com/detail?program=rdmanic&productId=52097&persona=live"])

    def test_sas_and_sata_disks_are_not_checked_without_a_model_matcher(self):
        for disk in self.esx65.disks:
            result = vsan_bundle.check_disk(self.hcl, disk)
            self.assertEqual(result.status, "not checked")

    def test_sas_and_sata_disks_use_a_plugged_in_model_matcher(self):
        disks = {d.name: d for d in self.esx65.disks}
        hdd = vsan_bundle.check_disk(self.hcl, disks[HDD], fake_model_lookup)
        ssd = vsan_bundle.check_disk(self.hcl, disks[SSD], fake_model_lookup)
        self.assertEqual(hdd.links, [
            "https://compatibilityguide.broadcom.com/detail?program=hdd&productId=39279&persona=live"])
        self.assertEqual(ssd.links, [
            "https://compatibilityguide.broadcom.com/detail?program=ssd&productId=38824&persona=live"])
        unknown = vsan_bundle.Disk("naa.x", model="NOSUCHDISK", ssd=False)
        self.assertEqual(vsan_bundle.check_disk(self.hcl, unknown, fake_model_lookup).status,
                         "no match")

    def test_command_line_on_esx65_raid_fixture(self):
        status, out, _ = self.run_main(ESX65, "--all-json", HCL_SMALL)
        self.assertEqual(status, 0)
        self.assertIn("HCL: found: " + "; ".join(PERC_LINKS), out)
        self.assertIn("HCL: cannot check: subsystem IDs (SVID/SSID) unknown", out)
        self.assertNotIn("HCL: not checked", out)
        self.assertIn("HCL: found: https://compatibilityguide.broadcom.com/detail?program=hdd&productId=39279&persona=live", out)
        self.assertIn("HCL: found: https://compatibilityguide.broadcom.com/detail?program=ssd&productId=38824&persona=live", out)

    def test_disk_model_lookup_uses_the_shared_name_matcher(self):
        self.assertIs(vsan_bundle.DISK_MODEL_LOOKUP, vsan_bundle.lookup_disk_by_model)
        disks = {d.name: d for d in self.esx65.disks}
        lookup = vsan_bundle.DISK_MODEL_LOOKUP
        # Exact product ID for the SAS HDD; the SATA SSD model is cut to 16 characters
        # ("INTEL SSDSC2BX80") and found as part of the product ID.
        hdd = vsan_bundle.check_disk(self.hcl, disks[HDD], lookup)
        ssd = vsan_bundle.check_disk(self.hcl, disks[SSD], lookup)
        self.assertEqual(hdd.links, [
            "https://compatibilityguide.broadcom.com/detail?program=hdd&productId=39279&persona=live"])
        self.assertEqual(ssd.links, [
            "https://compatibilityguide.broadcom.com/detail?program=ssd&productId=38824&persona=live"])
        spaced = vsan_bundle.Disk("naa.y", model=" st1200mm0088\t", ssd=False)
        self.assertEqual(vsan_bundle.check_disk(self.hcl, spaced, lookup).status, "found")
        unknown = vsan_bundle.Disk("naa.x", model="NOSUCHDISK", ssd=False)
        self.assertEqual(vsan_bundle.check_disk(self.hcl, unknown, lookup).status, "no match")
        nomodel = vsan_bundle.Disk("naa.z", model="  ", ssd=True)
        self.assertEqual(vsan_bundle.check_disk(self.hcl, nomodel, lookup).status, "cannot check")

    def test_command_line_on_nvme_fixture(self):
        status, out, _ = self.run_main("--all-json=" + HCL_SMALL, NVME)
        self.assertEqual(status, 0)
        self.assertEqual(out.count("HCL: cannot check: subsystem IDs (SVID/SSID) unknown"), 2)

    def test_missing_all_json_fails_on_stderr(self):
        status, out, err = self.run_main(ESX65, "--all-json", os.path.join(self.temp, "none.json"))
        self.assertEqual((status, out), (1, ""))
        self.assertIn("does not exist", err)

    def test_all_json_flag_without_a_path_is_a_usage_error(self):
        status, _, err = self.run_main(ESX65, "--all-json")
        self.assertEqual(status, 2)
        self.assertIn("--all-json", err)

if __name__ == "__main__":
    unittest.main()
