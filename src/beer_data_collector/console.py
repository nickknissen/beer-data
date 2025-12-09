import sys
import os
from tabulate import tabulate
import argparse
from datetime import datetime
import pytz

from beer_data_collector.data_collector import cached_shopify_data, cached_woocommerce_data, convert_shopify_to_standard, convert_woocommerce_to_standard
from beer_data_collector.storage import get_cache_file, get_csv_file, load_shop_cache, write_to_csv, find_beer_in_csv, load_all_beers_from_csv

WOOCOMMERCE_SHOPS = {
    "https://billigspecialoel.dk": "Billig Specialøl",
    "https://ol2go.dk": "ØL2GO",
    "https://thebeerhive.dk": "The beer hive",
    "https://olbiksen.dk": "Ølbiksen",
    "https://www.bestofbeers.dk/": "Best of beers",
}

SHOPIFY_SHOPS = {
    "https://hosrune.dk": "Hos Rune",
    "https://beershoppen.dk": "Beer shoppen",
    "https://agoodcase.dk": "A good case",
    "https://beermatch.dk": "Beermatch",
    "https://brygshoppen.dk": "Brygshoppen",
    "https://oltanken.dk": "Øltanken",
    "https://beerfam.dk": "BeerFam",
    "https://shop.alefarm.dk/": "Alefarm",
    "https://drikbeer.com/": "Drikbeer",
    "https://shop.gammabrewing.com/": "Gamma",
    "https://haandpluk.dk": "Haandpluk",

}

#https://rookiebeers.com/danskeoelwebshops/
UNKNOWN_SHOPS = {
    "https://www.beer-me.dk/": "Beer me",
    "https://drinkabeer.dk/": "Drinkabeer",
    "https://www.kihoskh.dk/": "kihoskh",

}

# Set console encoding to UTF-8
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

def print_usage():
    print("""Usage: 
    beer-scrape      # Scrape data from all shops and store in cache
    beer-prepare     # Process cached data and create CSV
    beer-search <beer_name>
    beer-list        # List beers with optional filtering
    beer-cleanup     # Remove cache and CSV files
    """)

def format_beer_table(beers, sort_by="price", sort_order="asc"):
    """Format beer data as a table"""
    # First sort the raw beer data before formatting
    def get_raw_sort_key(beer):
        if sort_by == "price":
            try:
                return float(beer["price"]) if beer["price"] != "N/A" else float('inf')
            except (ValueError, TypeError):
                return float('inf')
        elif sort_by == "name":
            return beer["title"].lower()
        elif sort_by == "vendor":
            return beer["vendor"].lower()
        elif sort_by == "type":
            return beer["type"].lower()
        elif sort_by == "shop":
            return beer["shop"].lower()
        elif sort_by == "created_at":
            # Handle created_at date sorting
            if not beer.get("created_at"):
                return "" if sort_order.lower() == "asc" else "9999-99-99"
            return beer.get("created_at", "")
        else:  # Default to price
            try:
                return float(beer["price"]) if beer["price"] != "N/A" else float('inf')
            except (ValueError, TypeError):
                return float('inf')
    
    # Sort the raw beer data
    sorted_beers = sorted(beers, key=get_raw_sort_key, reverse=(sort_order.lower() == "desc"))
    
    # Format the sorted beer data for display
    table_data = []
    for beer in sorted_beers:
        created_at = beer.get("created_at", "N/A")
        # Format created_at to be more readable if it exists
        if created_at and created_at != "N/A":
            try:
                # Try to parse ISO format and convert to a more readable format
                dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                created_at = dt.strftime("%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                # Keep as is if parsing fails
                pass
                
        table_data.append({
            "Name": beer["title"],
            "Vendor": beer["vendor"],
            "Type": beer["type"],
            "Price": f"${beer['price']}",
            "Original Price": f"${beer['compare_at_price']}" if beer["compare_at_price"] != "N/A" else "N/A",
            "Shop": beer["shop"],
            "Available": "Yes" if beer["available"] else "No",
            "Created At": created_at,
            "URL": f"\x1B]8;;{beer['url']}\x1B\\Link\x1B]8;;\x1B\\"  # ANSI escape sequence for clickable link
        })
    
    # Print table
    print()
    print(tabulate(table_data, headers="keys", tablefmt="grid"))
    print()

def search(query):
    """Search for beers in the CSV file"""
    csv_file = get_csv_file()
    matches = find_beer_in_csv(query, csv_file)
    
    if not matches:
        print(f"\nNo beers found matching '{query}'\n")
        return
    
    format_beer_table(matches)

def list_beers(args):
    """List beers with optional filtering"""
    csv_file = get_csv_file()
    
    if not os.path.exists(csv_file):
        print("Error: CSV file not found. Run beer-scrape and beer-prepare first.")
        sys.exit(1)
    
    all_beers = load_all_beers_from_csv(csv_file)
    
    if not all_beers:
        print("\nNo beers found in the database.\n")
        return
    
    # Apply filters
    filtered_beers = all_beers
    
    # Filter by vendor
    if args.vendor:
        filtered_beers = [beer for beer in filtered_beers 
                          if args.vendor.lower() in beer["vendor"].lower()]
    
    # Filter by type
    if args.type:
        filtered_beers = [beer for beer in filtered_beers 
                          if args.type.lower() in beer["type"].lower()]
    
    # Filter by shop
    if args.shop:
        filtered_beers = [beer for beer in filtered_beers 
                          if args.shop.lower() in beer["shop"].lower()]
    
    # Filter by min price
    if args.min_price is not None:
        filtered_beers = [beer for beer in filtered_beers 
                          if beer["price"] != "N/A" and float(beer["price"]) >= args.min_price]
    
    # Filter by max price
    if args.max_price is not None:
        filtered_beers = [beer for beer in filtered_beers 
                          if beer["price"] != "N/A" and float(beer["price"]) <= args.max_price]
    
    # Filter by availability
    if args.available is not None:
        filtered_beers = [beer for beer in filtered_beers 
                          if beer["available"] == args.available]
    
    # Filter by created_at date (if provided)
    if hasattr(args, 'created_after') and args.created_after:
        created_after = datetime.fromisoformat(args.created_after.replace('Z', '+00:00'))
        created_after = created_after.astimezone(pytz.utc)  # Convert to UTC
        filtered_beers = [beer for beer in filtered_beers 
                        if "created_at" in beer and beer["created_at"] and 
                        datetime.fromisoformat(beer["created_at"].replace('Z', '+00:00')).astimezone(pytz.utc) >= created_after]
    
    # Limit results
    if args.limit and args.limit > 0:
        filtered_beers = filtered_beers[:args.limit]
    
    if not filtered_beers:
        print("\nNo beers found matching the specified filters.\n")
        return
    
    # Print summary of filters applied
    print(f"\nFound {len(filtered_beers)} beers matching your filters:")
    if args.vendor:
        print(f"- Vendor contains: {args.vendor}")
    if args.type:
        print(f"- Type contains: {args.type}")
    if args.shop:
        print(f"- Shop contains: {args.shop}")
    if args.min_price is not None:
        print(f"- Min price: ${args.min_price}")
    if args.max_price is not None:
        print(f"- Max price: ${args.max_price}")
    if args.available is not None:
        print(f"- Available: {'Yes' if args.available else 'No'}")
    if hasattr(args, 'created_after') and args.created_after:
        print(f"- Created after: {args.created_after}")
    if args.limit and args.limit > 0:
        print(f"- Limited to: {args.limit} results")
    if args.sort_by:
        print(f"- Sorted by: {args.sort_by} ({args.sort_order})")
    
    format_beer_table(filtered_beers, args.sort_by, args.sort_order)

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
        print("Error: Cache file not found. Run beer-scrape first.")
        sys.exit(1)

    if os.path.exists(get_csv_file()):
        os.remove(get_csv_file())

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
        get_csv_file(),
        get_cache_file()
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
        # Handle the case when called with `uv run search`
        command = sys.argv[1] if len(sys.argv) > 1 else ""
    
    if command == "list":
        # Create parser for list command
        parser = argparse.ArgumentParser(description="List beers with optional filtering")
        parser.add_argument("--vendor", help="Filter by vendor name (case-insensitive partial match)")
        parser.add_argument("--type", help="Filter by beer type (case-insensitive partial match)")
        parser.add_argument("--shop", help="Filter by shop name (case-insensitive partial match)")
        parser.add_argument("--min-price", type=float, help="Filter by minimum price")
        parser.add_argument("--max-price", type=float, help="Filter by maximum price")
        parser.add_argument("--available", type=lambda x: x.lower() == 'true', 
                           help="Filter by availability (true/false)")
        parser.add_argument("--limit", type=int, help="Limit number of results")
        parser.add_argument("--sort-by", choices=["price", "name", "vendor", "type", "shop", "created_at"], 
                           default="price", help="Sort results by field (default: price)")
        parser.add_argument("--sort-order", choices=["asc", "desc"], default="asc",
                           help="Sort order: asc (ascending) or desc (descending) (default: asc)")
        parser.add_argument("--created-after", help="Filter by created_at date (ISO format)")
        
        # Parse args, but use the original sys.argv without the command part
        args = parser.parse_args(sys.argv[1:])
        list_beers(args)
    elif command == "search":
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
