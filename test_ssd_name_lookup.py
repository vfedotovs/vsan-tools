#!/usr/bin/python3
"""Tests for SSD lookup by model, product ID or part number (VST-003)."""
import unittest
from io import StringIO
from unittest.mock import patch

from get_hba_hcl_link import (
    find_devices_by_name,
    format_device_matches,
    get_ssd_search_input,
    lookup_ssd_by_name,
    main,
)

SSD_LINK = "https://example.com/ssd?productId="

# Small fixture shaped like all.json. The first two SSDs have no PCI IDs,
# like most SATA and SAS SSDs in the real HCL.
FIXTURE = {
    "data": {
        "controller": [],
        "hdd": [],
        "nic": [],
        "ssd": [
            {
                "id": 1,
                "model": "\t3.84TB 6G SATA 2.5in RI 5400PRO SSD",
                "productid": "Micron_5400_MTFD",
                "partnumber": "0231AK2G",
                "vendor": "ATA",
                "partnername": "Example Partner A",
                "vcglink": SSD_LINK + "1",
            },
            {
                "id": 2,
                "model": "1.2TB SSD SATA 6Gbps 2.5in",
                "productid": "SSDSC2BB012T7",
                "partnumber": "INE:SSDSC2BB012T7C1",
                "vendor": "ATA",
                "partnername": "Example Partner B",
                "vcglink": SSD_LINK + "2",
            },
            {
                "id": 3,
                "model": "1.6TB NVMe SSD",
                "productid": "NVME_MODEL_3",
                "partnumber": "PN-0003",
                "vendor": "NVMe",
                "partnername": "Example Partner C",
                "vid": "8086",
                "did": "a1d2",
                "svid": "1137",
                "ssid": "0101",
                "vcglink": SSD_LINK + "3",
            },
            {
                "id": 4,
                "model": "960GB SATA SSD",
                "productid": "Micron_5400_MTFD",
                "partnumber": "PN-0004",
                "vendor": "ATA",
                "partnername": "Example Partner D",
                "vcglink": SSD_LINK + "4",
            },
            {
                "id": 5,
                "model": "480GB SATA SSD PN-0004 spare",
                "productid": "OTHER_MODEL_5",
                "vcglink": SSD_LINK + "5",
            },
        ],
    }
}


def ids(matches):
    return [device["id"] for device in matches]


class TestFindDevicesByName(unittest.TestCase):
    def test_ssd_without_pci_ids_found_by_model(self):
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "1.2TB SSD SATA 6Gbps 2.5in")), [2])

    def test_ssd_without_pci_ids_found_by_part_number(self):
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "0231AK2G")), [1])
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "INE:SSDSC2BB012T7C1")), [2])

    def test_ssd_found_by_product_id(self):
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "SSDSC2BB012T7")), [2])

    def test_model_with_leading_whitespace_matches(self):
        # Entry 1's model starts with a tab in the HCL.
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "3.84TB 6G SATA 2.5in RI 5400PRO SSD")), [1])

    def test_case_and_extra_whitespace_ignored(self):
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "  1.2tb   ssd sata 6GBPS 2.5in ")), [2])
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "0231ak2g")), [1])

    def test_several_exact_matches_all_returned(self):
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "Micron_5400_MTFD")), [1, 4])

    def test_substring_match_when_no_exact_match(self):
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "5400PRO")), [1])

    def test_exact_match_preferred_over_substring(self):
        # Entry 4 has part number PN-0004; entry 5's model only contains it.
        self.assertEqual(ids(find_devices_by_name(FIXTURE, "ssd", "PN-0004")), [4])

    def test_no_match_and_empty_query(self):
        self.assertEqual(find_devices_by_name(FIXTURE, "ssd", "does-not-exist"), [])
        self.assertEqual(find_devices_by_name(FIXTURE, "ssd", "   "), [])

    def test_missing_fields_do_not_match(self):
        # Entry 5 has no part number; an empty query must not match it either.
        self.assertNotIn(5, ids(find_devices_by_name(FIXTURE, "ssd", "unknown")))


class TestFormatDeviceMatches(unittest.TestCase):
    def test_all_matches_listed_with_links(self):
        result = lookup_ssd_by_name(FIXTURE, "Micron_5400_MTFD")
        self.assertIn("Found 2 SSD match(es) for: Micron_5400_MTFD", result)
        self.assertIn("model: 3.84TB 6G SATA 2.5in RI 5400PRO SSD", result)
        self.assertIn("part number: 0231AK2G", result)
        self.assertIn("VSAN HCL link: " + SSD_LINK + "1", result)
        self.assertIn("model: 960GB SATA SSD", result)
        self.assertIn("VSAN HCL link: " + SSD_LINK + "4", result)

    def test_no_match_message(self):
        result = format_device_matches([], "nothing", "ssd")
        self.assertEqual(result, "No SSD match found in all.json for model, product ID or part number: nothing")


class TestSsdSearchInput(unittest.TestCase):
    @patch("builtins.input", side_effect=["1", "8086/a1d2/1137/0101"])
    def test_choose_pci_id(self, mock_input):
        with patch("sys.stdout", new=StringIO()):
            self.assertEqual(get_ssd_search_input(), ("pci", "8086/a1d2/1137/0101"))

    @patch("builtins.input", side_effect=["3", "2", "", "0231AK2G"])
    def test_choose_name_after_invalid_and_empty(self, mock_input):
        with patch("sys.stdout", new=StringIO()) as out:
            self.assertEqual(get_ssd_search_input(), ("name", "0231AK2G"))
        self.assertIn("Invalid input. Please enter 1 or 2.", out.getvalue())
        self.assertIn("Please enter a model, product ID or part number.", out.getvalue())


class TestSsdMainFlow(unittest.TestCase):
    def run_main(self, answers):
        with patch("get_hba_hcl_link.load_hcl_data", return_value=FIXTURE), \
                patch("builtins.input", side_effect=answers), \
                patch("sys.stdout", new=StringIO()) as out:
            main()
        return out.getvalue()

    def test_ssd_search_by_name_chosen(self):
        output = self.run_main(["4", "2", "0231AK2G"])
        self.assertIn("VSAN HCL link: " + SSD_LINK + "1", output)

    def test_ssd_pci_id_found(self):
        output = self.run_main(["4", "1", "8086/a1d2/1137/0101"])
        self.assertIn("Found PCI ID: 8086/a1d2/1137/0101", output)
        self.assertNotIn("search by name", output)

    def test_ssd_pci_id_not_found_then_search_by_part_number(self):
        output = self.run_main(["4", "1", "9999/9999/9999/9999", "INE:SSDSC2BB012T7C1"])
        self.assertIn("No match found in all.json for provided ID: 9999/9999/9999/9999", output)
        self.assertIn("VSAN HCL link: " + SSD_LINK + "2", output)

    def test_ssd_pci_id_not_found_and_skip(self):
        output = self.run_main(["4", "1", "9999/9999/9999/9999", ""])
        self.assertIn("No match found in all.json for provided ID: 9999/9999/9999/9999", output)
        self.assertNotIn("SSD match", output)

    def test_controller_flow_unchanged(self):
        output = self.run_main(["1", "9999/9999/9999/9999"])
        self.assertIn("No match found in all.json for provided ID: 9999/9999/9999/9999", output)
        self.assertNotIn("Search SSD by", output)


if __name__ == "__main__":
    unittest.main()
