# vsan-tools

CLI utilities for vSAN compatibility (HCL) checks:

- `get_hba_hcl_link.py` looks up the VMware Compatibility Guide (HCL) link for a
  device by its PCI ID in `all.json`.
- `vsan_bundle.py` reads the ESXi release, the storage controllers and the disks
  vSAN uses from an unpacked `vm-support` bundle.

## Get `all.json`

`get_hba_hcl_link.py` reads the HCL data from `all.json` in the current
directory. The file is not in the repository. Download it before the first run:

```sh
curl -o all.json https://partnerweb.vmware.com/service/vsan/all.json
```

Without it, the script prints `Error: File 'all.json' does not exist.` and this
download command, then exits.

## Look up an HCL link by PCI ID

Run the script and answer its prompts: choose a device type, then enter the PCI
ID as `VID/DID/SVID/SSID`:

```sh
./get_hba_hcl_link.py
```

Known limits:

- Controller and NIC lookups match on PCI ID only. Many SSD and all HDD entries
  in `all.json` have no PCI ID, so SSDs can also be searched, and HDDs are
  searched, by model, product ID or part number (see below).
- Every run prints two `DEBUG:` lines after the PCI ID is entered.

Sample output, captured with the `all.json` published on 15 Dec 2026. The item
counts change as the HCL changes, and the links may differ over time; older
versions of `all.json` used `http://www.vmware.com/resources/compatibility/...`
links.

```text
❯ ./get_hba_hcl_link.py
HCL all.json file has count of following items:
HBA controllers: 265
HDD disks: 1933
SSD and NVME disks: 6958
NIC cards: 355

Example of real controller ID:  VID/DID/SVID/SSID
Real HBA ID: 1000/0014/1137/020e
Found PCI ID: 1000/0014/1137/020e
VSAN HCL link: https://compatibilityguide.broadcom.com/detail?program=vsanio&productId=44545&persona=live

Please choose a device:
1: controller
2: hdd
3: nic
4: ssd or nvme
Enter the number corresponding to your choice: 4

You have selected: ssd

Please enter the input in format XXXX/XXXX/XXXX/XXXX: 1e0f/001F/1028/222B
Valid input received: 1e0f/001F/1028/222B
DEBUG: User selected device type: ssd
DEBUG: User provided pcid: 1e0f/001F/1028/222B
-- Get HCL link result ---
Found PCI ID: 1e0f/001F/1028/222B
VSAN HCL link: https://compatibilityguide.broadcom.com/detail?program=ssd&productId=56780&persona=live
```

The HDD option (2) asks for a model, product ID or part number instead of a PCI ID,
because HDD entries in `all.json` have no PCI IDs. Every matching entry is listed
with its HCL link.

The SSD option (4) first asks whether to search by PCI ID or by model, product ID
or part number. If a PCI ID search finds nothing, it offers a search by name.
Both options use the same matcher: it ignores case and whitespace, and prefers
exact matches over partial ones.

## Read a vm-support bundle

Print the ESXi release, the storage controllers and the disks vSAN uses, from one
unpacked `vm-support` bundle or a folder holding several (Python 3.7 or later):

```sh
./vsan_bundle.py /path/to/bundle-or-folder
```

The repository includes two trimmed bundles you can try it on:

```sh
./vsan_bundle.py fixtures
```

It reads the `vsan debug` listings when the bundle has them. ESXi 6.5 bundles lack
those, so it takes the controllers from the storage adapter list, `lspci` and the
vSAN health log. Anything the bundle does not record prints as `unknown`.
It leaves out network cards.

To also check the controllers and disks against the vSAN HCL, download `all.json`
and pass it with `--all-json`:

```sh
curl -o all.json https://partnerweb.vmware.com/service/vsan/all.json
./vsan_bundle.py /path/to/bundle-or-folder --all-json all.json
```

Each controller and disk then gets an `HCL:` line: `found:` followed by the HCL
link or links, `no match`, or `cannot check` when the bundle does not record the
full PCI ID (for example unknown subsystem IDs). Controllers and NVMe disks are
matched by PCI ID. SAS and SATA disks have no PCI ID, so the model the bundle
reports is looked up in the HDD or SSD list by model, product ID or part number,
with the same matcher as the HDD and SSD options of `get_hba_hcl_link.py` (case
and whitespace ignored, exact matches first, then partial ones). Bundles often
shorten the model to 16 characters, so a disk can match several entries; every
link is printed.

The script takes exactly one argument. With none it prints its usage and exits
with status 2; if the folder holds no bundle (a folder with `commands/`), it
prints an error and exits with status 1.

## Older helpers (legacy)

Three older helpers are in the repository. They are not tested and predate
`vsan_bundle.py`, which now covers the controller and disk listings the shell
scripts format. Whether to keep, fix or remove them is open (see `backlog.md`).

- `extract_hba_ids_form_cfg.sh`: run it with `bash` from a folder next to a
  bundle's `commands/` folder. It copies `../commands/localcli_vsan-debug-controller-list.txt`
  and `../commands/esxcfg-info_-a.txt` into the current folder, then writes the
  adapters used by vSAN to `only_vsan_vmhba.txt`, the others to
  `none_vsan_vmhba.txt`, and the NIC details to `nic_bci_ids.txt`. If
  `esxcfg-info_-a.txt` is missing, the NIC part fails but the script still exits
  with status 0.
- `format_vsan_config_awk.sh`: not executable, so run it as
  `bash ./format_vsan_config_awk.sh`. It prints a table of disks from `vdq.txt`
  (the root sample is named `vdq_-q--H.txt`, so copy it to `vdq.txt` first) and
  tables of the vSAN controllers from `localcli_vsan-debug-controller-list.txt`,
  both in the current folder.
- `improved_all_file_finder.py`: prints the path of every `vobd.all` file under
  the subfolders of the current folder.

## Roadmap

Planned work and its status are tracked in [`backlog.md`](backlog.md).

## Tests

`python3 -m unittest discover` runs all tests. See [`TEST_README.md`](TEST_README.md)
for details; note that `run_tests.py` runs only the `get_hba_hcl_link.py` tests.
