#!/usr/bin/python3
import json
import os
import re
import sys

def load_hcl_data(json_file='all.json'):
    """Load HCL data from JSON file with proper error handling."""
    if not os.path.exists(json_file):
        print(f"Error: File '{json_file}' does not exist.")
        print("Download file with command below:")
        print(" curl -o all.json https://partnerweb.vmware.com/service/vsan/all.json")
        sys.exit(1)
    
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Validate JSON structure
        if 'data' not in data:
            print("Error: Invalid JSON structure. 'data' key not found.")
            sys.exit(1)
        
        required_keys = ['controller', 'hdd', 'ssd', 'nic']
        for key in required_keys:
            if key not in data['data']:
                print(f"Error: Required key '{key}' not found in JSON data.")
                sys.exit(1)
        
        return data
    
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON format in '{json_file}': {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading file '{json_file}': {e}")
        sys.exit(1)

def print_hcl_statistics(data):
    """Print statistics about HCL data."""
    try:
        cont_list_len = len(data['data']['controller'])
        ssd_list_len = len(data['data']['ssd'])
        hdd_list_len = len(data['data']['hdd'])
        nic_list_len = len(data['data']['nic'])
        
        print("HCL all.json file has count of following items:")
        print(f"HBA controllers: {cont_list_len}")
        print(f"HDD disks: {hdd_list_len}")
        print(f"SSD and NVME disks: {ssd_list_len}")
        print(f"NIC cards: {nic_list_len}")
        print()
        
        return {
            'controller': cont_list_len,
            'ssd': ssd_list_len,
            'hdd': hdd_list_len,
            'nic': nic_list_len
        }
    except Exception as e:
        print(f"Error calculating statistics: {e}")
        sys.exit(1)

def get_device_link(data, dev_list_len: int, dev_pci_id: str, dev_type: str) -> str:
    """Get HCL link for a device by PCI ID."""
    try:
        # Fix: Remove -1 from range to include all devices
        for i in range(dev_list_len):
            device = data['data'][dev_type][i]
            
            # Use .get() for all fields to handle missing keys gracefully
            vid = device.get('vid')
            did = device.get('did')
            ssid = device.get('ssid')
            svid = device.get('svid')
            device_vcg_link = device.get('vcglink')
            
            # Skip devices with missing required fields
            if any(field is None for field in [vid, did, ssid, svid, device_vcg_link]):
                continue
            
            full_pci_id = f"{vid}/{did}/{svid}/{ssid}"
            
            if full_pci_id.lower() == dev_pci_id.lower():
                return f"Found PCI ID: {dev_pci_id}\nVSAN HCL link: {device_vcg_link}"
        
        return f"No match found in all.json for provided ID: {dev_pci_id}"
    
    except Exception as e:
        return f"Error searching for device: {e}"

# Fields searched by find_devices_by_name, for entries that have no PCI IDs.
NAME_FIELDS = ('model', 'productid', 'partnumber')

def normalize_name(value) -> str:
    """Case-fold a model, product ID or part number and collapse its whitespace."""
    if value is None:
        return ''
    return ' '.join(str(value).replace('\xa0', ' ').split()).casefold()

def find_devices_by_name(data, dev_type: str, query: str) -> list:
    """Find entries of dev_type by model, product ID or part number.

    The one name matcher for SSDs (VST-003) and HDDs (VST-004), whose
    all.json entries often carry no PCI IDs. The comparison ignores case and
    whitespace (leading, trailing and repeated, including tabs and
    non-breaking spaces). Entries where one of the fields equals the query
    are returned; only if there is no such entry are entries where a field
    contains the query returned. All matches are returned, in file order.
    """
    wanted = normalize_name(query)
    if not wanted:
        return []

    exact = []
    partial = []
    for device in data['data'][dev_type]:
        values = [normalize_name(device.get(field)) for field in NAME_FIELDS]
        values = [value for value in values if value]
        if wanted in values:
            exact.append(device)
        elif any(wanted in value for value in values):
            partial.append(device)
    return exact if exact else partial

def format_device_matches(matches: list, query: str, dev_type: str) -> str:
    """Format every match from find_devices_by_name with its HCL link."""
    label = dev_type.upper()
    if not matches:
        return f"No {label} match found in all.json for model, product ID or part number: {query}"

    lines = [f"Found {len(matches)} {label} match(es) for: {query}"]
    for number, device in enumerate(matches, 1):
        model = ' '.join(str(device.get('model') or '').replace('\xa0', ' ').split()) or 'unknown'
        lines.append(f"{number}. model: {model}")
        lines.append(f"   product ID: {device.get('productid') or 'unknown'}"
                     f" | part number: {device.get('partnumber') or 'unknown'}"
                     f" | vendor: {device.get('partnername') or device.get('vendor') or 'unknown'}")
        lines.append(f"   VSAN HCL link: {device.get('vcglink') or 'no HCL link'}")
    return '\n'.join(lines)

def get_ssd_search_input():
    """Ask how to search SSDs: by PCI ID, or by model, product ID or part number.

    Returns ("pci", pci_id) or ("name", query).
    """
    while True:
        try:
            print("\nSearch SSD by:")
            print("1: PCI ID")
            print("2: model, product ID or part number")
            choice = input("Enter the number corresponding to your choice: ").strip()
            if choice not in ('1', '2'):
                print("Invalid input. Please enter 1 or 2.")
                continue

            if choice == '1':
                return "pci", get_valid_input()

            while True:
                query = input("Enter the SSD model, product ID or part number: ").strip()
                if query:
                    return "name", query
                print("Please enter a model, product ID or part number.")

        except KeyboardInterrupt:
            print("\nOperation cancelled by user.")
            sys.exit(0)
        except EOFError:
            print("\nEnd of input reached.")
            sys.exit(0)

def lookup_ssd_by_name(data, query: str) -> str:
    """Look up SSD entries by model, product ID or part number and format them."""
    return format_device_matches(find_devices_by_name(data, 'ssd', query), query, 'ssd')

def ask_ssd_name_after_miss():
    """After an SSD PCI ID was not found, optionally ask for a name to search by.

    Returns the query, or None if the user leaves it empty.
    """
    try:
        query = input("Enter an SSD model, product ID or part number to search by name, "
                      "or press Enter to skip: ").strip()
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(0)
    except EOFError:
        print("\nEnd of input reached.")
        sys.exit(0)
    return query or None

def get_valid_input():
    """Get valid PCI ID input from user."""
    pattern = r'^[a-zA-Z0-9]{4}/[a-zA-Z0-9]{4}/[a-zA-Z0-9]{4}/[a-zA-Z0-9]{4}$'
    
    while True:
        try:
            user_input = input("Please enter the input in format XXXX/XXXX/XXXX/XXXX: ").strip()
            
            if re.match(pattern, user_input):
                print(f"Valid input received: {user_input}")
                return user_input
            else:
                print("Invalid input. Each section must contain exactly 4 alphanumeric characters. Please try again.")
        
        except KeyboardInterrupt:
            print("\nOperation cancelled by user.")
            sys.exit(0)
        except EOFError:
            print("\nEnd of input reached.")
            sys.exit(0)

def get_disk_links(data, query: str, dev_type: str = 'hdd') -> str:
    """Get HCL links for disks matching a model, product ID or part number."""
    try:
        matches = find_devices_by_name(data, dev_type, query)
        label = dev_type.upper()

        if not matches:
            return f"No match found in all.json for provided {label} model, product ID or part number: {query}"

        noun = "match" if len(matches) == 1 else "matches"
        lines = [f"Found {len(matches)} {label} {noun} for: {query}"]
        for entry in matches:
            lines.append(
                f"  {entry.get('vendor', 'unknown')} {entry.get('productid', '')} | "
                f"{entry.get('model', '')} | part number: {entry.get('partnumber') or '-'} | "
                f"partner: {entry.get('partnername', 'unknown')}"
            )
            lines.append(f"  VSAN HCL link: {entry.get('vcglink', 'unknown')}")
        return "\n".join(lines)

    except Exception as e:
        return f"Error searching for device: {e}"

def get_disk_query():
    """Get a disk model, product ID or part number from user."""
    while True:
        try:
            user_input = input("Please enter the HDD model, product ID or part number: ").strip()

            if user_input:
                print(f"Valid input received: {user_input}")
                return user_input
            print("Invalid input. Please enter a model, product ID or part number.")

        except KeyboardInterrupt:
            print("\nOperation cancelled by user.")
            sys.exit(0)
        except EOFError:
            print("\nEnd of input reached.")
            sys.exit(0)

def get_device_choice():
    """Get device type choice from user."""
    choices = {
        1: "controller",
        2: "hdd", 
        3: "nic",
        4: "ssd"
    }
    
    while True:
        try:
            print("\nPlease choose a device:")
            print("1: controller")
            print("2: hdd")
            print("3: nic")
            print("4: ssd or nvme")
            
            user_input = input("Enter the number corresponding to your choice: ").strip()
            
            if not user_input:
                print("Please enter a valid number.")
                continue
            
            user_choice = int(user_input)
            
            if user_choice in choices:
                print(f"\nYou have selected: {choices[user_choice]}")
                return choices[user_choice]
            else:
                print("Invalid input. Please enter a number between 1 and 4.")
        
        except ValueError:
            print("Invalid input. Please enter a valid number.")
        except KeyboardInterrupt:
            print("\nOperation cancelled by user.")
            sys.exit(0)
        except EOFError:
            print("\nEnd of input reached.")
            sys.exit(0)

def main():
    """Main function to orchestrate the HCL lookup process."""
    try:
        # Load HCL data
        data = load_hcl_data()
        
        # Print statistics
        stats = print_hcl_statistics(data)
        
        # Example lookup
        print("Example of real controller ID: VID/DID/SVID/SSID")
        print("Real HBA ID: 1000/0014/1137/020e")
        real_hba = "1000/0014/1137/020e"
        print(get_device_link(data, stats['controller'], real_hba, 'controller'))
        print()
        
        # Get user input
        user_device_choice = get_device_choice()
        # HDD entries have no PCI IDs, so look them up by model, product ID or part number (VST-004)
        if user_device_choice == 'hdd':
            user_disk_input = get_disk_query()

            print(f"DEBUG: User selected device type: {user_device_choice}")
            print(f"DEBUG: User provided model, product ID or part number: {user_disk_input}")

            print("-- Get HCL link result ---")
            print(get_disk_links(data, user_disk_input, 'hdd'))
            return

        if user_device_choice == 'ssd':
            search_by, user_input = get_ssd_search_input()
        else:
            search_by, user_input = "pci", get_valid_input()

        print(f"DEBUG: User selected device type: {user_device_choice}")
        print(f"DEBUG: User provided {'pcid' if search_by == 'pci' else 'model, product ID or part number'}: {user_input}")

        # Lookup device
        print("-- Get HCL link result ---")
        if search_by == "name":
            print(lookup_ssd_by_name(data, user_input))
        else:
            result = get_device_link(data, stats[user_device_choice], user_input, user_device_choice)
            print(result)
            # Many SSDs have no PCI IDs, so offer a search by name when the PCI ID is not found.
            if user_device_choice == 'ssd' and result.startswith("No match found"):
                query = ask_ssd_name_after_miss()
                if query:
                    print(lookup_ssd_by_name(data, query))
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
