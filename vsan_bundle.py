#!/usr/bin/python3
"""Read the storage controllers and vSAN disks from unpacked ESXi vm-support bundles.

Usage: vsan_bundle.py <folder>   (one bundle, or a folder holding several)
"""
import os
import re
import sys
from dataclasses import dataclass, field
from typing import List, Optional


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


def format_host(host):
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
    lines.append("vSAN disks: {}".format(len(host.disks)))
    for d in host.disks:
        lines.append("  {}".format(d.name))
        lines.append("    {} {}  revision: {}  {}  tier: {}  size MiB: {}  adapter: {}".format(
            show(d.vendor), show(d.model), show(d.revision),
            {True: "SSD", False: "HDD", None: "unknown type"}[d.ssd],
            show(d.tier), show(d.size_mib), show(d.adapter)))
        if d.vid:
            lines.append("    PCI ID: {}".format(d.pci_id or "{}/{}/?/?".format(d.vid, d.did)))
    return "\n".join(lines)


def main(argv):
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    hosts = read_bundles(argv[0])
    if not hosts:
        print("No vm-support bundle (a folder with commands/) in: {}".format(argv[0]),
              file=sys.stderr)
        return 1
    print("\n\n".join(format_host(h) for h in hosts))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
