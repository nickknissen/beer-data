import sys
import os
from tabulate import tabulate

from beer_data_collector.data_collector import cached_shopify_data, cached_woocommerce_data, convert_shopify_to_standard, convert_woocommerce_to_standard
from beer_data_collector.storage import get_cache_file, get_csv_file, load_shop_cache, write_to_csv, find_beer_in_csv

WOOCOMMERCE_SHOPS = {
    "https://billigspecialoel.dk": "Billig Specialøl",
    "https://ol2go.dk": "ØL2GO",
    "https://thebeerhive.dk": "The beer hive",
    "https://olbiksen.dk/": "Ølbiksen",
}

SHOPIFY_SHOPS = {
    "https://hosrune.dk": "Hos Rune",
    "https://beershoppen.dk": "Beer shoppen",
    "https://agoodcase.dk": "A good case"
}

# Set console encoding to UTF-8
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

def print_usage():
    print("""Usage: 
    beer-scrape      # Scrape data from all shops and store in cache
    beer-prepare     # Process cached data and create CSV
    beer-search <beer_name>
    beer-cleanup     # Remove cache and CSV files
    """)

def search(query):
    """Search for beers in the CSV file"""
    csv_file = os.path.join(os.path.dirname(__file__), "..", "..", "beers.csv")
    matches = find_beer_in_csv(query, csv_file)
    
    if not matches:
        print(f"\nNo beers found matching '{query}'\n")
        return
    
    # Format output
    table_data = []
    for beer in matches:
        table_data.append({
            "Name": beer["title"],
            "Vendor": beer["vendor"],
            "Type": beer["type"],
            "Price": f"${beer['price']}",
            "Original Price": f"${beer['compare_at_price']}" if beer["compare_at_price"] != "N/A" else "N/A",
            "Shop": beer["shop"],
            "Available": "Yes" if beer["available"] else "No",
            "URL": f"\x1B]8;;{beer['url']}\x1B\\Link\x1B]8;;\x1B\\"  # ANSI escape sequence for clickable link
        })
    
    # Sort by price
    def get_sort_key(beer):
        try:
            return float(beer["Price"].replace("$", ""))
        except ValueError:
            return float('inf')
    
    table_data.sort(key=get_sort_key)
    
    # Print table
    print()
    print(tabulate(table_data, headers="keys", tablefmt="grid"))
    print()

def scrape():
    """Fetch data from all configured shops and store in cache"""
    beers = []

    for shop_url, shop_name in WOOCOMMERCE_SHOPS.items():
        print(f"Fetching data from {shop_name}...")
        products = cached_woocommerce_data(shop_url, shop_name)
        beers.extend(products)

    
    for shop_url, shop_name in SHOPIFY_SHOPS.items():
        print(f"Fetching data from {shop_name}...")
        shop_beers = cached_shopify_data(shop_url, shop_name)
        beers.extend(shop_beers)
    
def prepare():
    """Process cached data and create CSV"""

    cache_file = get_cache_file()

    if not os.path.exists(cache_file):
        print("Error: Cache file not found. Run beer:scrape first.")
        sys.exit(1)

    for shop_name in WOOCOMMERCE_SHOPS.values():
        print(f"Processing {shop_name}...")

        products = load_shop_cache(cache_file, shop_name)

        beers = [convert_woocommerce_to_standard(product, shop_name) for product in products]
        write_to_csv(beers, get_csv_file())

    for shop_url, shop_name in SHOPIFY_SHOPS.items():
        print(f"Processing {shop_name}...")

        products = load_shop_cache(cache_file, shop_name)

        beers = [convert_shopify_to_standard(product, shop_name, shop_url) for product in products]
        write_to_csv(beers, get_csv_file())


def cleanup():
    """Clean up data files"""
    files_to_remove = [
        os.path.join(os.path.dirname(__file__), "..", "..", "beers.csv"),
        os.path.join(os.path.dirname(__file__), "..", "..", "cache.json")
    ]

    for file in files_to_remove:
        try:
            os.remove(file)
            print(f"Removed {os.path.basename(file)}")
        except FileNotFoundError:
            pass  # File doesn't exist, skip silently

def main():
    """Main entry point for command-line interface"""
    # Get the script name from sys.argv[0]
    script_name = os.path.basename(sys.argv[0])
    
    # Extract the command from the script name
    if script_name.startswith("beer-"):
        command = script_name[5:].replace(".cmd", "")  # Remove .cmd extension for Windows
    else:
        # Handle the case when call-d with `uv run search`
        command = script_name
        
    if command == "search":
        if len(sys.argv) < 2:
            print("Error: Missing search query")
            print_usage()
            sys.exit(1)
        search(sys.argv[1])
    elif command == "scrape":
        scrape()
    elif command == "prepare":
        prepare()
    elif command == "cleanup":
        cleanup()
    else:
        print_usage()
        sys.exit(1)

if __name__ == "__main__":
    main()
