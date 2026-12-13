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


if __name__ == "__main__":
    unittest.main()
