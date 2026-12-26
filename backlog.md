# vsan-tools backlog

Derived from a review of the code on `main` at `9d9bac6` (15 Dec 2026), laid out like vlrdb's `backlog.md`. Updated 26 Dec 2026 against `main` at `c9c0be9` (after PRs #6 to #11). Every item points at the code that justifies it; findings that were reproduced during the review say **verified**, measurements say **measured**, and anything inferred from reading alone says so. Items marked **idea** are not backed by the README or an issue and need the maintainer's decision. Nothing here is a commitment: priorities are a proposal for the maintainer.

## Where work was left

Snapshot updated 26 Dec 2026 against `main` at `c9c0be9`.

- **Last change:** [PR #11](https://github.com/vfedotovs/vsan-tools/pull/11), "feat: check bundle controllers and disks against the HCL (VST-005)", merged 15 Dec 2026 (commit `c9c0be9`). Since this backlog was written ([PR #6](https://github.com/vfedotovs/vsan-tools/pull/6)), all five P1 items were merged on 15 Dec 2026:
  - [PR #7](https://github.com/vfedotovs/vsan-tools/pull/7): CI workflow running the tests on Python 3.8 to 3.13 (VST-008)
  - [PR #8](https://github.com/vfedotovs/vsan-tools/pull/8): README update; the roadmap now points to this file (VST-010)
  - [PR #9](https://github.com/vfedotovs/vsan-tools/pull/9): HDD lookup by model, product ID or part number (VST-004)
  - [PR #10](https://github.com/vfedotovs/vsan-tools/pull/10): SSD lookup by model, product ID or part number (VST-003)
  - [PR #11](https://github.com/vfedotovs/vsan-tools/pull/11): `vsan_bundle.py --all-json` checks controllers and disks against the HCL (VST-005)
- **Nothing in progress:** no open pull requests. The two other remote branches (`fm/vsan-drop-vlr-r1`, `inf/read-vsan-controllers-and-disks-from-a-vm-e745`) belong to merged PRs #4 and #5.
- **Roadmap:** the README "Roadmap" section now points to this file. Both roadmap items that were open when this backlog was written (SSD lookup by model or part number, VST-003, and the bundle HCL check, VST-005) are done.
- **Open issues:** [#2](https://github.com/vfedotovs/vsan-tools/issues/2) (SSD option crashes with `NameError`) and [#3](https://github.com/vfedotovs/vsan-tools/issues/3) (NIC HCL link not working), both opened 25 Oct 2024. Neither reproduces any more (see the re-check below), but both are still open on GitHub, with no comments (VST-001, VST-002).
- **Current state of the tools:**
  - `get_hba_hcl_link.py`: interactive HCL link lookup in `all.json`. Controllers and NICs are looked up by PCI ID. SSDs can be looked up by PCI ID or by model, product ID or part number, and a PCI ID search that finds nothing offers the name search (VST-003). HDDs are looked up by model, product ID or part number (VST-004). The name matcher, `find_devices_by_name`, ignores case and whitespace and prefers exact matches over partial ones. Every run still prints `DEBUG:` lines (VST-013).
  - `vsan_bundle.py`: prints each host's ESXi release, storage controllers and vSAN disks from an unpacked bundle. With `--all-json PATH` it adds an `HCL:` line for each controller and disk (VST-005): controllers and NVMe disks are matched by PCI ID, SAS/SATA disks by model. It still leaves out network cards (VST-006).
  - Older helpers: `extract_hba_ids_form_cfg.sh`, `format_vsan_config_awk.sh` and `improved_all_file_finder.py` are now described in the README as legacy, but still have no tests, and whether to keep, fix or remove them is undecided (VST-011).
- **Tests (measured 26 Dec 2026, Python 3.13.5):** `python3 -m unittest discover` runs 95 tests, all passing (39 in `test_get_hba_hcl_link.py`, 19 in `test_ssd_name_lookup.py`, 37 in `test_vsan_bundle.py`). `python3 run_tests.py` still runs only 22 `get_hba_hcl_link` tests (VST-009).
- **CI:** `.github/workflows/ci.yml` (VST-008) runs `python3 -m unittest discover` on Python 3.8, 3.9, 3.10, 3.11, 3.12 and 3.13 on ubuntu-24.04, on pushes to `main` and on pull requests. The run for `c9c0be9` passed on all six versions.
- **Open action items:** 9 of 14 are still open, all P2 (VST-001, VST-002, VST-006, VST-007, VST-009, VST-011, VST-012, VST-013, VST-014). The 5 P1 items are done. See Summary.

### Issue #2 and #3 re-check (15 Dec 2026; both issues still open on 26 Dec 2026)

| Issue | Reported | Now | Status |
|---|---|---|---|
| [#2](https://github.com/vfedotovs/vsan-tools/issues/2) | Choosing SSD, then `1000/0097/1028/1f53`, crashed with `NameError: name 'hba_pci_id' is not defined` | **Verified:** no crash. The name `hba_pci_id` is gone from the code since `36bfe20` ("Improve error handling in get_hba_hcl_link.py", 17 Aug 2025). The same input now prints `No match found in all.json for provided ID: 1000/0097/1028/1f53`, because that ID is a controller (HBA330 Mini, product 40063), not an SSD. | Fixed; issue still open (VST-001) |
| [#3](https://github.com/vfedotovs/vsan-tools/issues/3) | Choosing NIC, then `15b3/101f/15b3/0014`, printed no link | **Verified:** prints `Found PCI ID: 15b3/101f/15b3/0014` and `https://compatibilityguide.broadcom.com/detail?program=rdmanic&productId=52097&persona=live`, the same product (52097) as in the issue. | Fixed; issue still open (VST-002) |

## Priorities and sizes

- **P0**: do first. A defect or gap that gives wrong answers or hides breakage.
- **P1**: next. Real defects or missing safety nets with a user-visible effect, or the next step of the README roadmap.
- **P2**: later. Improvements, hardening, hygiene.
- Size: **S** ≤ 1 day, **M** 2-4 days, **L** > 1 week (rough, for one maintainer).
- Status: **open**, or **fixed, issue open** for work that is done in code but not closed on GitHub.

## Summary

Total **14** items: **P0 0**, **P1 5**, **P2 9**.

Status on 26 Dec 2026: **5 done** (all P1) and **9 open** (all P2). VST-001 and VST-002 are fixed in code, but their regression-test and issue-closing work is not finished and issues #2 and #3 are still open, so they count as open.

| Theme | Items | P0 | P1 | P2 |
|---|---|---|---|---|
| Bugs | 4 | 0 | 2 | 2 |
| Features | 3 | 0 | 1 | 2 |
| Tests / CI | 2 | 0 | 1 | 1 |
| Docs / hygiene | 5 | 0 | 1 | 4 |

### Index by priority

**P1**
- VST-003 (Bugs, M): SSDs without PCI IDs cannot be looked up; lookup by model or part number is missing (**done**)
- VST-004 (Bugs, S): HDD lookup by PCI ID can never match, because HDD entries in `all.json` have no PCI IDs (**done**)
- VST-005 (Features, M): Connect `vsan_bundle.py` to the HCL lookup (**done**)
- VST-008 (Tests / CI, S): Add a GitHub Actions workflow that runs the tests (**done**)
- VST-010 (Docs / hygiene, S): Update the README: typo, stale roadmap, missing helper docs (**done**)

**P2**
- VST-001 (Bugs, S): Issue #2 no longer reproduces; add a regression test and close it
- VST-002 (Bugs, S): Issue #3 no longer reproduces; add a NIC lookup test and close it
- VST-006 (Features, M): Read network cards from a bundle (idea)
- VST-007 (Features, S): Check driver, firmware and release support against `all.json` (idea)
- VST-009 (Tests / CI, S): `run_tests.py` skips the `vsan_bundle` tests
- VST-011 (Docs / hygiene, S): Decide the fate of the older shell and Python helpers
- VST-012 (Docs / hygiene, S): Move the root sample `.txt` files into `fixtures/`
- VST-013 (Docs / hygiene, S): Remove the `DEBUG:` lines and add command-line arguments to `get_hba_hcl_link.py`
- VST-014 (Docs / hygiene, S): Add `.gitignore`; decide on a LICENSE

### Suggested order

1. Done: VST-008 (CI), VST-004 and VST-003 (lookups), VST-005 (bundle to HCL) and VST-010 (README).
2. Next: VST-001 and VST-002 (finish the regression tests, then close #2 and #3 once the maintainer agrees).
3. Then the other P2 items as capacity allows. VST-006, VST-007, VST-011 and VST-014 only after a maintainer decision.

---

## Bugs

### VST-001 [P2] Issue #2 no longer reproduces; add a regression test and close it

- **Size:** S  |  **Status:** fixed, issue open  |  **Depends on:** none  |  **Issue:** [#2](https://github.com/vfedotovs/vsan-tools/issues/2)
- **Description:** Issue #2 reports a crash when the SSD option is chosen: `NameError: name 'hba_pci_id' is not defined`. **Verified:** on `9d9bac6` the crash is gone; `get_device_link` now builds its "no match" message from `dev_pci_id` (`get_hba_hcl_link.py`, `get_device_link`). The fix came with `36bfe20` (Aug 2025), which rewrote the error handling. When this item was written, no test ran `main()` through the SSD choice. Since PR #10 (VST-003), `TestSsdMainFlow` in `test_ssd_name_lookup.py` runs `main()` with the SSD choice and a PCI ID (mocking `input`), both when the ID is found (`test_ssd_pci_id_found`) and when it is not (`test_ssd_pci_id_not_found_and_skip`), so the regression test is in place. Issue #2 is still open.
- **Files affected:** `get_hba_hcl_link.py` (`main`), `test_get_hba_hcl_link.py`
- **Acceptance criteria:**
  - [x] A test feeds `main()` the SSD choice and a PCI ID (mocking `input`) and checks that it prints a result or "No match found" without an exception (done by PR #10, `test_ssd_name_lookup.py`)
  - [ ] Issue #2 is closed with a comment naming the fixing commit, if the maintainer agrees

### VST-002 [P2] Issue #3 no longer reproduces; add a NIC lookup test and close it

- **Size:** S  |  **Status:** fixed, issue open  |  **Depends on:** none  |  **Issue:** [#3](https://github.com/vfedotovs/vsan-tools/issues/3)
- **Description:** Issue #3 says NIC HCL link generation "currently not working" for `15b3/101f/15b3/0014`. **Verified:** the same input now returns the link for product 52097, the entry quoted in the issue. `test_get_hba_hcl_link.py` has a lookup test for the SSD type (`test_get_device_link_ssd_type`) but none for `nic`. Since then, PR #9 (VST-004) added HDD lookup tests (`TestHddIdentifierLookup`, `test_main_hdd_choice_asks_for_model_and_finds_links`), and PR #11 (VST-005) added `test_nic_is_matched_by_pci_id` in `test_vsan_bundle.py`, which checks `15b3/101f/15b3/0014`, the ID from issue #3, through `get_device_link` against `fixtures/hcl-small.json` and expects product 52097. A direct `nic` lookup test in `test_get_hba_hcl_link.py` is still missing, and issue #3 is still open.
- **Files affected:** `test_get_hba_hcl_link.py`, `test_data.json`
- **Acceptance criteria:**
  - [ ] Lookup tests for `dev_type="nic"` and `dev_type="hdd"` against `test_data.json` (for HDD this needs VST-004 first, or the test records the current "No match" behaviour)
  - [ ] Issue #3 is closed with a comment showing the output, if the maintainer agrees

### VST-003 [P1] SSDs without PCI IDs cannot be looked up; lookup by model or part number is missing

- **Size:** M  |  **Status:** done  |  **Depends on:** none  |  **Source:** README "Feature rodamp", unchecked item; related to closed [#1](https://github.com/vfedotovs/vsan-tools/issues/1)
- **Description:** `get_device_link` skips any entry that lacks `vid`, `did`, `svid`, `ssid` or `vcglink`. That was the fix for #1 (crash on SSDs without a `vid` key), but it leaves those SSDs unfindable by PCI ID. **Measured** on the `all.json` of 15 Dec 2026: 4590 of 6958 SSD entries (66%) have no `vid`, so only 2368 can be found. The README lists "implement device lookup by model or part number" as open work; SSD entries carry `model`, `productid`, `partnumber` and `vendor`.
- **Files affected:** `get_hba_hcl_link.py` (`get_device_link`, `get_valid_input`), `test_get_hba_hcl_link.py`, `README.md`
- **Acceptance criteria:**
  - [x] When a PCI ID is not found for SSD, or when the user chooses it, the tool can search SSD entries by model, product ID or part number
  - [x] Several matches are all listed, with their HCL links
  - [x] Tests cover an SSD entry without PCI IDs found by model and by part number
  - [x] README roadmap item ticked when done

### VST-004 [P1] HDD lookup by PCI ID can never match

- **Size:** S  |  **Status:** done  |  **Depends on:** none
- **Description:** The HDD option (2) asks for a PCI ID in the `XXXX/XXXX/XXXX/XXXX` format and searches the `hdd` list. **Measured:** none of the 1933 HDD entries in the `all.json` of 15 Dec 2026 has `vid`, `did`, `svid` or `ssid`; they are keyed by `productid`, `model`, `partnumber`, `vendor` and `capacity`. **Verified:** every HDD lookup therefore ends in "No match found". Not filed as an issue.
- **Files affected:** `get_hba_hcl_link.py` (`get_device_choice`, `get_valid_input`, `get_device_link`), `test_get_hba_hcl_link.py`
- **Acceptance criteria:**
  - [x] The HDD option asks for a model, product ID or part number instead of a PCI ID, and finds matching HDD entries (can share the lookup from VST-003)
  - [x] Test with an HDD entry from `test_data.json` or a small fixture
  - [x] README example or text updated if the prompt changes

## Features

### VST-005 [P1] Connect `vsan_bundle.py` to the HCL lookup

- **Size:** M  |  **Status:** done  |  **Depends on:** VST-003, VST-004 for disks
- **Description:** The README says `vsan_bundle.py` "does not check the HCL yet", and the README roadmap's open item is "Implement PCID load from ESXI vm-support log bundle configuration files". PR #5 did the reading half: `Controller.pci_id` returns `VID/DID/SVID/SSID`, and NVMe disks copy their adapter's PCI IDs. Nothing passes those IDs to `get_device_link`. On bundles without the vSAN debug listings (ESXi 6.5), subsystem IDs can be missing, and the output then shows `vid/did/?/?`. SAS and SATA disks have no PCI IDs at all; the bundle gives their vendor, model and revision.
- **Files affected:** `vsan_bundle.py`, `get_hba_hcl_link.py` (`load_hcl_data`, `get_device_link`), `test_vsan_bundle.py`, `README.md`
- **Acceptance criteria:**
  - [x] `vsan_bundle.py <folder>` can load `all.json` (optional, so the current output still works without it) and prints the HCL link for each controller with a full PCI ID
  - [x] Controllers or NVMe disks with unknown subsystem IDs are reported as "cannot check" rather than "no match"
  - [x] SAS/SATA disks are matched by model or product ID, using VST-003 and VST-004
  - [x] Tests on `fixtures/esx65-raid` and `fixtures/nvme` with a small `all.json` fixture
  - [x] README updated; roadmap item ticked

### VST-006 [P2] Read network cards from a bundle (idea)

- **Size:** M  |  **Status:** open  |  **Depends on:** VST-005
- **Description:** **Idea.** The README says `vsan_bundle.py` "leaves out network cards", and `all.json` has a `nic` list whose lookup works (VST-002). `extract_hba_ids_form_cfg.sh` already pulls NIC PCI IDs out of `esxcfg-info_-a.txt`. Whether NIC output is wanted is the maintainer's call.
- **Files affected:** `vsan_bundle.py`, `test_vsan_bundle.py`, `fixtures/`
- **Acceptance criteria:**
  - [ ] Decision recorded on whether bundles should list NICs
  - [ ] If yes: NICs with PCI IDs are listed per host, from a bundle file that records them, with a fixture and tests

### VST-007 [P2] Check driver, firmware and release support against `all.json` (idea)

- **Size:** S to M  |  **Status:** open  |  **Depends on:** VST-005
- **Description:** **Idea.** `vsan_bundle.py` records each controller's driver name, driver version and firmware, and the host's ESXi release; `parse_release` maps it "to the release name all.json uses". `all.json` entries list, per release, the supported drivers and firmwares. A link alone does not say whether the installed driver and firmware are supported. The `all.json` of 15 Dec 2026 lists releases from ESXi 7.0 on, so ESXi 6.5 hosts (the `esx65-raid` fixture) would have no release entry.
- **Files affected:** `vsan_bundle.py`, `test_vsan_bundle.py`
- **Acceptance criteria:**
  - [ ] Decision recorded on whether this is wanted
  - [ ] If yes: per controller, show whether the driver and firmware are listed for the host's release, and say "release not in HCL" when the release is absent

## Tests / CI

### VST-008 [P1] Add a GitHub Actions workflow that runs the tests

- **Size:** S  |  **Status:** done  |  **Depends on:** none
- **Description:** The repository has no workflows, so pull requests get no automatic test run. The tests need only the standard library. **Verified:** `python3 -m unittest discover` passes 44 tests on Python 3.13.5. The README says `vsan_bundle.py` needs Python 3.7 or later, and `TEST_README.md` says 3.6+.
- **Files affected:** `.github/workflows/ci.yml` (new)
- **Acceptance criteria:**
  - [x] A workflow runs `python3 -m unittest discover` on pushes and pull requests (`.github/workflows/ci.yml`)
  - [x] It runs on the oldest supported Python and on a current one (matrix 3.8 to 3.13 on ubuntu-24.04; 3.7, the README's minimum, is only offered on the retiring ubuntu-22.04 runner, so it is not tested)
  - [x] `TEST_README.md` mentions the workflow

### VST-009 [P2] `run_tests.py` skips the `vsan_bundle` tests

- **Size:** S  |  **Status:** open  |  **Depends on:** none
- **Description:** `run_tests.py` imports a fixed list of test classes from `test_get_hba_hcl_link` only. **Measured (26 Dec 2026):** it runs 22 tests, while discovery runs 95. `TEST_README.md` says so, but its heading "Run all tests" above `python3 run_tests.py` suggests otherwise.
- **Files affected:** `run_tests.py`, `TEST_README.md`
- **Acceptance criteria:**
  - [ ] `run_tests.py` runs both suites (for example by discovery), and `--list` shows the `vsan_bundle` tests
  - [ ] Or `run_tests.py` is removed and the docs point to `python3 -m unittest discover`

## Docs / hygiene

### VST-010 [P1] Update the README: typo, stale roadmap, missing helper docs

- **Size:** S  |  **Status:** done  |  **Depends on:** none
- **Description:** `README.md` has the heading "Feature rodamp" (roadmap). Its checklist still shows "Implement PCID load from ESXI vm-support log bundle configuration files" as not done, although PR #5 added `vsan_bundle.py`. The README does not mention `all.json` being needed next to `get_hba_hcl_link.py` except inside the sample output, and says nothing about the shell scripts or `improved_all_file_finder.py`. The `get_hba_hcl_link.py` sample output still shows the old `http://www.vmware.com/resources/compatibility/...` links; **verified** that `all.json` now returns `https://compatibilityguide.broadcom.com/detail?...` links.
- **Files affected:** `README.md`
- **Acceptance criteria:**
  - [x] Heading fixed; roadmap reflects PR #5 (partly done, HCL check still to do)
  - [x] Short section on how to get `all.json` and on the older helpers, or a note that they are legacy
  - [x] Sample output matches current `all.json` links, or says links may differ

### VST-011 [P2] Decide the fate of the older shell and Python helpers

- **Size:** S  |  **Status:** open  |  **Depends on:** none
- **Description:** Three helpers predate `vsan_bundle.py` and have no tests. Since PR #8 (VST-010) the README describes them under "Older helpers (legacy)" and says their fate is open:
  - `extract_hba_ids_form_cfg.sh` copies `../commands/localcli_vsan-debug-controller-list.txt` and `../commands/esxcfg-info_-a.txt`, so it only works from a particular folder layout, and writes `only_vsan_vmhba.txt`, `none_vsan_vmhba.txt` and `nic_bci_ids.txt`.
  - `format_vsan_config_awk.sh` reads `vdq.txt`, which is not in the repository (the sample is `vdq_-q--H.txt`), is not executable, and uses `awk` arrays whose order is unspecified.
  - `improved_all_file_finder.py` finds `vobd.all` files under the current folder and runs on import; nothing else in the repository refers to `vobd.all`.
  `vsan_bundle.py` now covers the controller and disk listings the shell scripts format.
- **Files affected:** `extract_hba_ids_form_cfg.sh`, `format_vsan_config_awk.sh`, `improved_all_file_finder.py`, `README.md`
- **Acceptance criteria:**
  - [ ] Decision recorded for each helper: keep and document, fix, or remove
  - [ ] Kept helpers get a README line and, where useful, a test

### VST-012 [P2] Move the root sample `.txt` files into `fixtures/`

- **Size:** S  |  **Status:** open  |  **Depends on:** none
- **Description:** `localcli_vsan-debug-controller-list.txt`, `localcli_vsan-debug-disk-list.txt` and `vdq_-q--H.txt` sit in the repository root next to the code. They are not unused: `test_vsan_bundle.py` (`SAMPLES`) copies them into temporary bundles, `TEST_README.md` names the controller list as test data, and `format_vsan_config_awk.sh` reads the controller list.
- **Files affected:** the three `.txt` files, `test_vsan_bundle.py`, `TEST_README.md`, `format_vsan_config_awk.sh`
- **Acceptance criteria:**
  - [ ] The files move to a folder such as `fixtures/samples/`, with history kept (`git mv`)
  - [ ] Tests and docs point at the new location; `python3 -m unittest discover` passes

### VST-013 [P2] Remove the `DEBUG:` lines and add command-line arguments to `get_hba_hcl_link.py`

- **Size:** S  |  **Status:** open  |  **Depends on:** none
- **Description:** `main()` prints `DEBUG: User selected device type: ...` and `DEBUG: User provided pcid: ...` (or `... model, product ID or part number: ...` for the name searches added by VST-003 and VST-004) on every run (**verified** 26 Dec 2026). It always loads `all.json` from the current folder and always asks interactively; there is no way to pass the device type, PCI ID or `all.json` path on the command line, which VST-005 would have benefited from. `load_hcl_data` also calls `sys.exit(1)` on errors; VST-005 worked around this in `vsan_bundle.py` (`load_hcl` catches `SystemExit`), but `load_hcl_data` itself still exits.
- **Files affected:** `get_hba_hcl_link.py`, `test_get_hba_hcl_link.py`
- **Acceptance criteria:**
  - [ ] No `DEBUG:` output in normal runs
  - [ ] Optional arguments such as `--json`, `--type` and `--pci-id` allow a non-interactive lookup; without them the interactive flow stays
  - [ ] Loading errors raise an exception or return an error that callers can report

### VST-014 [P2] Add `.gitignore`; decide on a LICENSE

- **Size:** S  |  **Status:** open  |  **Depends on:** none
- **Description:** There is no `.gitignore`, so `all.json` (about 23 MB), `__pycache__/` and the output files of the shell scripts can be committed by accident. The repository is public and has no LICENSE, so reuse terms are unstated (owner decision).
- **Files affected:** `.gitignore` (new), `LICENSE` (new, if decided)
- **Acceptance criteria:**
  - [ ] `.gitignore` covers `all.json`, `__pycache__/`, `*.pyc` and the helper output files
  - [ ] LICENSE decision recorded by the maintainer

---

## Not assessed in this review

- Real vm-support bundles: `vsan_bundle.py` was run only on the committed fixtures and the root sample files.
- Python 3.7, the README's minimum: CI (VST-008) now runs the tests on Python 3.8 to 3.13, but 3.7 is not tested.
- Whether the HCL links open correctly in a browser; only the printed URLs were checked.
- `improved_all_file_finder.py` and the two shell scripts were read, not run on real bundles.
