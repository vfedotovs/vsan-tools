#!/usr/bin/python3
"""Read the storage controllers and vSAN disks from unpacked ESXi vm-support bundles.

Usage: vsan_bundle.py <folder> [--all-json all.json]
       (one bundle, or a folder holding several)

With --all-json, each controller and disk is also checked against the vSAN HCL
file all.json, and its HCL result is printed under it.
"""
import contextlib
import io
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Callable, List, Optional

import get_hba_hcl_link


@dataclass
class Controller:
    name: str
    display_name: Optional[str] = None
    used_by_vsan: Optional[bool] = None
    vid: Optional[str] = None
    did: Optional[str] = None
    svid: Optional[str] = None
    ssid: Optional[str] = None
    driver_name: Optional[str] = None
    driver_version: Optional[str] = None
    firmware: Optional[str] = None

    @property
    def pci_id(self):
        """VID/DID/SVID/SSID as all.json keys it, or None unless all four are known."""
        parts = (self.vid, self.did, self.svid, self.ssid)
        return "/".join(parts) if all(parts) else None


@dataclass
class Disk:
    name: str
    vendor: Optional[str] = None
    model: Optional[str] = None
    revision: Optional[str] = None
    ssd: Optional[bool] = None
    tier: Optional[str] = None  # "cache" or "capacity"
    size_mib: Optional[int] = None
    adapter: Optional[str] = None
    # PCI IDs are filled for NVMe disks only, where the disk is the PCI device.
    vid: Optional[str] = None
    did: Optional[str] = None
    svid: Optional[str] = None
    ssid: Optional[str] = None

    pci_id = Controller.pci_id


@dataclass
class Host:
    name: str
    release: Optional[str] = None
    controllers: List[Controller] = field(default_factory=list)
    disks: List[Disk] = field(default_factory=list)


def _read(bundle, *path):
    try:
        with open(os.path.join(bundle, *path), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _fields(block):
    """'Key: value' lines of one record. The first occurrence wins over nested repeats."""
    result = {}
    for line in block.splitlines():
        key, colon, value = line.partition(":")
        if colon:
            result.setdefault(key.strip(), value.strip())
    return result


def _sections(text):
    """{header: fields} for listings whose records start with an unindented name line."""
    # A bundle's localcli output ends the name with a colon; esxcli's own output does not.
    parts = re.split(r"^(\S.*?):?[ \t]*$", text, flags=re.M)
    return {name: _fields(body) for name, body in zip(parts[1::2], parts[2::2])}


def _flag(value):
    return {"true": True, "1": True, "false": False, "0": False}.get(value)


def _number(value):
    return int(value) if value and value.isdigit() else None


def _value(value):
    return None if value in (None, "", "None") else value


def parse_release(text):
    """Map `vmware -vl` output to the release name all.json uses, such as 'ESXi 7.0 U3'."""
    update = re.search(r"ESXi (\d+\.\d+)(?:\.\d+)? Update (\d+)", text)
    if update:
        return "ESXi {} U{}".format(*update.groups())
    ga = re.search(r"ESXi (\d+\.\d+)(?:\.\d+)? GA\b", text)
    return "ESXi " + ga.group(1) if ga else None


def _controller_list(text):
    """Controllers from `localcli vsan debug controller list`."""
    controllers = []
    for block in re.split(r"^(?=Device Name:)", text, flags=re.M):
        info = _fields(block)
        name = info.get("Device Name", "").rstrip(":")
        if not name:
            continue
        ids = info.get("PCI ID", "").split("/")
        vid, did, svid, ssid = ids if len(ids) == 4 else (None,) * 4
        controllers.append(Controller(
            name=name,
            display_name=_value(info.get("Device Display Name")),
            used_by_vsan=_flag(info.get("Used By VSAN")),
            vid=vid, did=did, svid=svid, ssid=ssid,
            driver_name=_value(info.get("Driver Name")),
            driver_version=_value(info.get("Driver Version")),
            firmware=_value(info.get("Firmware Version")),
        ))
    return controllers


def _pci_address(bus, device, function):
    return int(bus, 16), int(device, 16), int(function, 16)


def _lspci(text):
    """[(address, adapter name or None, vid, did, description)] from `lspci -v`."""
    pattern = (r"^[0-9a-f]{4}:([0-9a-f]{2}):([0-9a-f]{2})\.([0-7]) (.*)\n"
               r"\s*Class [0-9a-f]{4}: ([0-9a-f]{4}):([0-9a-f]{4})")
    devices = []
    for bus, dev, func, title, vid, did in re.findall(pattern, text, flags=re.M):
        tag = re.search(r"\s*\[(vmhba\d+)\]\s*$", title)
        description = title[:tag.start()] if tag else title
        devices.append((_pci_address(bus, dev, func), tag.group(1) if tag else None,
                        vid, did, description.partition(": ")[2] or None))
    return devices


def _health_log_controllers(text):
    """{PCI address: ids and firmware} from the vSAN health service's vendor tool dumps.

    The log cuts one JSON dump into several lines at arbitrary characters, so the
    line prefixes go before anything is matched.
    """
    joined = "".join(re.findall(r"^\S+ VSANMGMTSVC: (.*)", text, flags=re.M))
    found = {}
    starts = [m.start() for m in re.finditer(r'"PCI Address"', joined)]
    for start, end in zip(starts, starts[1:] + [len(joined)]):
        dump = joined[start:end]

        def value(key):
            match = re.search(r'"%s" : "?([^",\\]+)' % key, dump)
            return match.group(1) if match else None

        address = re.match(r'"PCI Address" : "\w\w:(\w\w):(\w\w):(\w\w)"', dump)
        ids = [value(k) for k in ("Vendor Id", "Device Id", "SubVendor Id", "SubDevice Id")]
        if address and all(i and i.isdigit() for i in ids):
            found[_pci_address(*address.groups())] = {
                "ids": ["%04x" % int(i) for i in ids],
                # all.json lists RAID controller firmware by package build, not "FW Version".
                "firmware": value("FW Package Build"),
            }
    return found


def _adapters_without_vsan_debug(bundle):
    """Controllers for bundles that lack the vSAN debug controller list, as on ESXi 6.5."""
    lspci = _lspci(_read(bundle, "commands", "lspci_-v.txt"))
    by_address = {d[0]: d for d in lspci}
    vibs = dict(re.findall(r"^(\S+)[ \t]+(\S+)",
                           _read(bundle, "commands", "localcli_software-vib-list.txt"), re.M))
    health = _health_log_controllers(_read(bundle, "var", "run", "log", "vsanmgmt.log"))

    # name -> (driver, PCI address, description)
    adapters = {}
    listing = _read(bundle, "commands", "localcli_storage-core-adapter-list.txt")
    row = r"^(vmhba\d+)\s+(\S+)\s+\S+\s+\S+.*?\s\((\S*)\)[ \t]*(.*)$"
    for name, driver, pci, description in re.findall(row, listing, flags=re.M):
        match = re.match(r"[0-9a-f]{4}:([0-9a-f]{2}):([0-9a-f]{2})\.([0-7])", pci)
        adapters[name] = (driver, _pci_address(*match.groups()) if match else None,
                          description.strip() or None)
    for address, name, _, _, description in lspci:
        # A USB controller is tagged with its vmhba too, but the listed adapter has no PCI address.
        if name and name not in adapters:
            adapters[name] = (None, address, description)

    controllers = []
    for name, (driver, address, description) in adapters.items():
        controller = Controller(name=name, display_name=description, driver_name=driver)
        if driver:
            controller.driver_version = vibs.get(driver.replace("_", "-"))
        if address in by_address:
            controller.vid, controller.did = by_address[address][2:4]
        extra = health.get(address)
        if extra and extra["ids"][:2] == [controller.vid, controller.did]:
            controller.svid, controller.ssid = extra["ids"][2:]
            controller.firmware = extra["firmware"]
        controllers.append(controller)
    return controllers


def _vsan_disks(bundle):
    """Disks vSAN uses, from whichever of the three vSAN listings the bundle has."""
    disks = {}

    def add(name, **facts):
        disk = disks.setdefault(name, Disk(name))
        for key, value in facts.items():
            if value is not None and getattr(disk, key) is None:
                setattr(disk, key, value)

    text = _read(bundle, "commands", "localcli_vsan-debug-disk-list.txt")
    for block in re.split(r"^UUID\b", text, flags=re.M)[1:]:
        info = _fields(block)
        if info.get("Name"):
            add(info["Name"], model=_value(info.get("Model")), ssd=_flag(info.get("SSD")),
                tier=_value(info.get("Disk Tier", "").lower()))

    listing = _read(bundle, "commands", "localcli_vsan-storage-list.txt")
    for name, info in _sections(listing).items():
        if _flag(info.get("Used by this host")):
            capacity = _flag(info.get("Is Capacity Tier"))
            add(name, ssd=_flag(info.get("Is SSD")),
                tier=None if capacity is None else "capacity" if capacity else "cache")

    text = _read(bundle, "commands", "vdq_-q--H.txt")
    for block in re.split(r"DiskResult\[\d+\]:", text)[1:]:
        info = _fields(block)
        if info.get("Name") and info.get("State") == "In-use for VSAN":
            ssd = _flag(info.get("IsSSD?"))
            capacity = _flag(info.get("IsCapacityFlash?"))
            tier = None
            if ssd is False or capacity:
                tier = "capacity"
            elif ssd and capacity is False:
                tier = "cache"
            add(info["Name"], ssd=ssd, tier=tier, size_mib=_number(info.get("Size(MB)")))
    return list(disks.values())


def read_host(bundle):
    """Read one unpacked bundle. Whatever the bundle does not record stays None."""
    uname = _read(bundle, "commands", "uname_-a.txt").split()
    host = Host(
        name=uname[1] if len(uname) > 1 else os.path.basename(os.path.abspath(bundle)),
        release=parse_release(_read(bundle, "commands", "vmware_-vl.txt")),
    )
    host.disks = _vsan_disks(bundle)

    devices = _sections(_read(bundle, "commands", "localcli_storage-core-device-list.txt"))
    paths = _sections(_read(bundle, "commands", "localcli_storage-core-path-list.txt"))
    adapter_of = {p.get("Device"): p.get("Adapter") for p in paths.values()}
    for disk in host.disks:
        info = devices.get(disk.name, {})
        disk.vendor = _value(info.get("Vendor"))
        disk.model = _value(info.get("Model")) or disk.model
        disk.revision = _value(info.get("Revision"))
        disk.size_mib = _number(info.get("Size")) or disk.size_mib
        if disk.ssd is None:
            disk.ssd = _flag(info.get("Is SSD"))
        disk.adapter = adapter_of.get(disk.name)

    host.controllers = _controller_list(
        _read(bundle, "commands", "localcli_vsan-debug-controller-list.txt"))
    if not host.controllers:
        host.controllers = _adapters_without_vsan_debug(bundle)
        used = {d.adapter for d in host.disks if d.adapter}
        for controller in host.controllers:
            controller.used_by_vsan = controller.name in used if used else None

    by_name = {c.name: c for c in host.controllers}
    for disk in host.disks:
        nvme = disk.vendor == "NVMe" or disk.name.startswith("t10.NVMe")
        controller = by_name.get(disk.adapter)
        if nvme and controller:
            disk.vid, disk.did = controller.vid, controller.did
            disk.svid, disk.ssid = controller.svid, controller.ssid
    return host


def read_bundles(folder):
    """Hosts for a bundle folder, or for every bundle directly inside a folder."""
    if os.path.isdir(os.path.join(folder, "commands")):
        return [read_host(folder)]
    try:
        entries = sorted(os.listdir(folder))
    except OSError:
        return []
    bundles = (os.path.join(folder, entry) for entry in entries)
    return [read_host(b) for b in bundles if os.path.isdir(os.path.join(b, "commands"))]


# --- HCL check ---------------------------------------------------------------
#
# Devices with a full PCI ID are looked up with get_hba_hcl_link.get_device_link.
# Disks without PCI IDs (SAS and SATA) can only be found by model or product ID.
# main() passes those to DISK_MODEL_LOOKUP, a function (data, disk, dev_type) ->
# list of matching all.json entries, each a dict with a "vcglink" key. An empty
# list means no match. It is lookup_disk_by_model, which uses the shared name
# matcher of VST-003 (SSD) and VST-004 (HDD).

DiskModelLookup = Callable[[dict, "Disk", str], List[dict]]


def lookup_disk_by_model(data, disk, dev_type):
    """all.json entries of dev_type ("ssd" or "hdd") matching the disk's model.

    The bundle reports the SCSI product ID as the model (often cut to 16
    characters), so get_hba_hcl_link.find_devices_by_name compares it with the
    model, product ID and part number of each entry: exact matches first, then
    entries that contain it.
    """
    return get_hba_hcl_link.find_devices_by_name(data, dev_type, disk.model or "")


DISK_MODEL_LOOKUP: Optional[DiskModelLookup] = lookup_disk_by_model


class HclResult:
    """What the HCL check found for one device."""

    def __init__(self, status, links=(), detail=None):
        self.status = status  # "found", "no match", "cannot check" or "not checked"
        self.links = list(links)
        self.detail = detail

    def __str__(self):
        if self.status == "found":
            return "found: " + "; ".join(self.links)
        return self.status + (": " + self.detail if self.detail else "")


def load_hcl(path):
    """Load all.json through get_hba_hcl_link.load_hcl_data, or return None on error.

    load_hcl_data prints its own error and exits; here the error goes to stderr
    and the caller decides the exit status.
    """
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            return get_hba_hcl_link.load_hcl_data(path)
    except SystemExit:
        sys.stderr.write(out.getvalue())
        return None


def lookup_pci_id(data, dev_type, pci_id):
    """HCL links for a full VID/DID/SVID/SSID in the controller, ssd or nic list.

    get_device_link returns only its first match as text, so the same PCI ID is
    looked up again in what is left, to list every match.
    """
    links = []
    rest = list(data["data"][dev_type])
    while rest:
        text = get_hba_hcl_link.get_device_link(
            {"data": {dev_type: rest}}, len(rest), pci_id, dev_type)
        marker = "VSAN HCL link:"
        if not text.startswith("Found PCI ID:") or marker not in text:
            break
        link = text.split(marker, 1)[1].strip()
        index = next((i for i, e in enumerate(rest) if e.get("vcglink") == link
                      and "/".join(str(e.get(k)) for k in ("vid", "did", "svid", "ssid")).lower()
                      == pci_id.lower()), None)
        if index is None:
            break
        del rest[index]
        if link not in links:
            links.append(link)
    return links


def _pci_result(data, dev_type, device):
    parts = (device.vid, device.did, device.svid, device.ssid)
    if not any(p and p != "?" for p in parts):
        return HclResult("cannot check", detail="no PCI ID in the bundle")
    if not all(p and p != "?" for p in parts):
        return HclResult("cannot check", detail="subsystem IDs (SVID/SSID) unknown")
    links = lookup_pci_id(data, dev_type, device.pci_id)
    if links:
        return HclResult("found", links)
    return HclResult("no match", detail="PCI ID {} not in the {} list".format(
        device.pci_id, dev_type))


def check_controller(data, controller):
    return _pci_result(data, "controller", controller)


def check_nic(data, nic):
    """HCL result for a NIC matched by PCI ID. vsan_bundle.py does not read NICs
    from bundles yet (VST-006), so nothing calls this for now."""
    return _pci_result(data, "nic", nic)


def _is_nvme(disk):
    return bool(disk.vid) or disk.vendor == "NVMe" or disk.name.startswith("t10.NVMe")


def check_disk(data, disk, model_lookup=None):
    """HCL result for a vSAN disk.

    NVMe disks are PCI devices and are matched by PCI ID in the ssd list.
    SAS and SATA disks have no PCI IDs; they go to model_lookup, if there is one.
    """
    if _is_nvme(disk):
        return _pci_result(data, "ssd", disk)
    dev_type = {True: "ssd", False: "hdd"}.get(disk.ssd)
    if dev_type is None:
        return HclResult("cannot check", detail="disk type (SSD or HDD) unknown")
    if model_lookup is None:
        return HclResult("not checked", detail=(
            "SAS/SATA disks have no PCI ID and no model lookup was given"))
    if not (disk.model or "").strip():
        return HclResult("cannot check", detail="no model in the bundle")
    links = []
    for entry in model_lookup(data, disk, dev_type):
        link = entry.get("vcglink")
        if link and link not in links:
            links.append(link)
    if links:
        return HclResult("found", links)
    return HclResult("no match", detail="model {} not in the {} list".format(
        disk.model, dev_type))


def format_host(host, hcl=None, model_lookup=None):
    def show(value):
        if value is None:
            return "unknown"
        if isinstance(value, bool):
            return "yes" if value else "no"
        return str(value)

    lines = ["Host: {}".format(host.name), "Release: {}".format(show(host.release))]
    lines.append("Controllers: {}".format(len(host.controllers)))
    for c in host.controllers:
        lines.append("  {}  {}".format(c.name, show(c.display_name)))
        if c.pci_id:
            pci = c.pci_id
        else:
            pci = "{}/{}/?/?".format(c.vid, c.did) if c.vid else "unknown"
        lines.append("    used by vSAN: {}  PCI ID: {}".format(show(c.used_by_vsan), pci))
        lines.append("    driver: {} {}  firmware: {}".format(
            show(c.driver_name), show(c.driver_version), show(c.firmware)))
        if hcl is not None:
            lines.append("    HCL: {}".format(check_controller(hcl, c)))
    lines.append("vSAN disks: {}".format(len(host.disks)))
    for d in host.disks:
        lines.append("  {}".format(d.name))
        lines.append("    {} {}  revision: {}  {}  tier: {}  size MiB: {}  adapter: {}".format(
            show(d.vendor), show(d.model), show(d.revision),
            {True: "SSD", False: "HDD", None: "unknown type"}[d.ssd],
            show(d.tier), show(d.size_mib), show(d.adapter)))
        if d.vid:
            lines.append("    PCI ID: {}".format(d.pci_id or "{}/{}/?/?".format(d.vid, d.did)))
        if hcl is not None:
            lines.append("    HCL: {}".format(check_disk(hcl, d, model_lookup)))
    return "\n".join(lines)


def _parse_args(argv):
    """(folder, all.json path or None), or None if the arguments are wrong."""
    args = list(argv)
    all_json = None
    flag = "--all-json"
    for i, arg in enumerate(args):
        if arg == flag:
            if i + 1 >= len(args):
                return None
            all_json = args[i + 1]
            del args[i:i + 2]
            break
        if arg.startswith(flag + "="):
            all_json = arg[len(flag) + 1:]
            del args[i]
            break
    if len(args) != 1 or args[0].startswith("-"):
        return None
    return args[0], all_json


def main(argv):
    parsed = _parse_args(argv)
    if parsed is None:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    folder, all_json = parsed
    hcl = None
    if all_json is not None:
        hcl = load_hcl(all_json)
        if hcl is None:
            return 1
    hosts = read_bundles(folder)
    if not hosts:
        print("No vm-support bundle (a folder with commands/) in: {}".format(folder),
              file=sys.stderr)
        return 1
    print("\n\n".join(format_host(h, hcl, DISK_MODEL_LOOKUP) for h in hosts))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
