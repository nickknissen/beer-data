import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytz
from tabulate import tabulate

from beer_data_collector.data_collector import (
    cached_shopify_data,
    cached_woocommerce_data,
    convert_shopify_to_standard,
    convert_woocommerce_to_standard,
)
from beer_data_collector.data_filter import is_taste_box_or_gift_card
from beer_data_collector.database import get_db_connection, get_db_path, init_database
from beer_data_collector.db_storage import (
    complete_scrape_run,
    fail_scrape_run,
    insert_availability_if_changed,
    insert_price_if_changed,
    start_scrape_run,
    upsert_beer,
    upsert_brewery,
    upsert_listing,
    upsert_shop,
)
from beer_data_collector.queries import (
    get_availability_history,
    get_new_beers,
    get_newly_available_beers,
    get_price_history,
    search_beers,
)
from beer_data_collector.storage import (
    get_cache_file,
    get_csv_file,
    load_shop_cache,
)

# Constants
MIN_BREWERY_NAME_LENGTH = 5
MAX_SEARCH_RESULTS_DISPLAY = 10
MIN_ARGV_LENGTH_FOR_SEARCH = 2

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

# https://rookiebeers.com/danskeoelwebshops/
UNKNOWN_SHOPS = {
    "https://www.beer-me.dk/": "Beer me",
    "https://drinkabeer.dk/": "Drinkabeer",
    "https://www.kihoskh.dk/": "kihoskh",
}

# Set console encoding to UTF-8
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")


def print_usage():
    print("""Usage:
    beer-scrape      # Scrape data from all shops and store in cache
    beer-prepare     # Process cached data and populate database
    beer-search <beer_name>
    beer-list        # List beers with optional filtering
    beer-history     # Show price/availability history for a beer
    beer-trending    # Show new or restocked beers
    beer-cleanup     # Remove cache, CSV, and database files
    """)


def format_beer_table(beers, sort_by="price", sort_order="asc"):
    """Format beer data as a table"""

    # First sort the raw beer data before formatting
    def get_raw_sort_key(beer):  # noqa: PLR0911
        if sort_by == "price":
            try:
                return float(beer["price"]) if beer["price"] != "N/A" else float("inf")
            except (ValueError, TypeError):
                return float("inf")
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
                return float(beer["price"]) if beer["price"] != "N/A" else float("inf")
            except (ValueError, TypeError):
                return float("inf")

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
                dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                created_at = dt.strftime("%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                # Keep as is if parsing fails
                pass

        table_data.append(
            {
                "Name": beer["title"],
                "Vendor": beer["vendor"],
                "Type": beer["type"],
                "Price": f"${beer['price']}",
                "Original Price": f"${beer['compare_at_price']}"
                if beer["compare_at_price"] != "N/A"
                else "N/A",
                "Shop": beer["shop"],
                "Available": "Yes" if beer["available"] else "No",
                "Created At": created_at,
                # ANSI escape sequence for clickable link
                "URL": f"\x1b]8;;{beer['url']}\x1b\\Link\x1b]8;;\x1b\\",
            }
        )

    # Print table
    print()
    print(tabulate(table_data, headers="keys", tablefmt="grid"))
    print()


def search(query):
    """Search for beers in the database"""
    db_path = get_db_path()

    if not Path(db_path).exists():
        print("Error: Database not found. Run beer-scrape and beer-prepare first.")
        sys.exit(1)

    with get_db_connection(db_path) as conn:
        matches = search_beers(conn, query)

    if not matches:
        print(f"\nNo beers found matching '{query}'\n")
        return

    format_beer_table(matches)


def list_beers(args):
    """List beers with optional filtering"""
    db_path = get_db_path()

    if not Path(db_path).exists():
        print("Error: Database not found. Run beer-scrape and beer-prepare first.")
        sys.exit(1)

    # Build filters dictionary
    filters = {
        "vendor": args.vendor if hasattr(args, "vendor") and args.vendor else None,
        "type": args.type if hasattr(args, "type") and args.type else None,
        "shop": args.shop if hasattr(args, "shop") and args.shop else None,
        "min_price": args.min_price
        if hasattr(args, "min_price") and args.min_price is not None
        else None,
        "max_price": args.max_price
        if hasattr(args, "max_price") and args.max_price is not None
        else None,
        "available": args.available
        if hasattr(args, "available") and args.available is not None
        else None,
        "created_after": args.created_after
        if hasattr(args, "created_after") and args.created_after
        else None,
        "limit": args.limit if hasattr(args, "limit") and args.limit else None,
        "sort_by": args.sort_by if hasattr(args, "sort_by") and args.sort_by else "price",
        "sort_order": args.sort_order if hasattr(args, "sort_order") and args.sort_order else "asc",
    }

    with get_db_connection(db_path) as conn:
        beers = search_beers(conn, "", filters)

    if not beers:
        print("\nNo beers found matching the specified filters.\n")
        return

    # Print summary of filters applied
    print(f"\nFound {len(beers)} beers matching your filters:")
    if filters["vendor"]:
        print(f"- Vendor contains: {filters['vendor']}")
    if filters["type"]:
        print(f"- Type contains: {filters['type']}")
    if filters["shop"]:
        print(f"- Shop contains: {filters['shop']}")
    if filters["min_price"] is not None:
        print(f"- Min price: ${filters['min_price']}")
    if filters["max_price"] is not None:
        print(f"- Max price: ${filters['max_price']}")
    if filters["available"] is not None:
        print(f"- Available: {'Yes' if filters['available'] else 'No'}")
    if filters["created_after"]:
        print(f"- Created after: {filters['created_after']}")
    if filters["limit"] and filters["limit"] > 0:
        print(f"- Limited to: {filters['limit']} results")
    if filters["sort_by"]:
        print(f"- Sorted by: {filters['sort_by']} ({filters['sort_order']})")

    format_beer_table(beers, filters["sort_by"], filters["sort_order"])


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


def normalize_beer_title(title):
    """Clean up beer title by removing unwanted characters

    Args:
        title (str): Raw beer title

    Returns:
        str: Normalized title
    """
    if not title:
        return title

    title = title.strip()

    # List of quote characters to check (regular and Unicode)
    # Using Unicode code points for clarity
    quote_pairs = [
        ("'", "'"),  # Regular single quotes (ASCII)
        ('"', '"'),  # Regular double quotes (ASCII)
        ("\u2018", "\u2019"),  # Unicode left and right single quotes
        ("\u201c", "\u201d"),  # Unicode left and right double quotes
        ("\u2018", "\u2018"),  # Same left single quote both sides
        ("\u2019", "\u2019"),  # Same right single quote both sides
        ("\u201c", "\u201c"),  # Same left double quote both sides
        ("\u201d", "\u201d"),  # Same right double quote both sides
    ]

    # Remove surrounding quotes
    for start_quote, end_quote in quote_pairs:
        if title.startswith(start_quote) and title.endswith(end_quote):
            title = title[len(start_quote) : -len(end_quote)].strip()
            break

    return title


def extract_brewery_from_title(title, vendor):
    """Extract brewery name from title if vendor is empty

    Args:
        title (str): Beer title
        vendor (str): Vendor field (may be empty)

    Returns:
        tuple: (brewery_name, clean_title)
    """
    # If vendor is already set, use it
    if vendor and vendor.strip():
        return vendor.strip(), title

    # Common patterns for brewery in title (try both beginning and end):

    # Pattern 1: Brewery at the END - "Beer Name - Details - Brewery Name"
    # This matches Beer shoppen format
    if " - " in title:
        parts = title.split(" - ")
        last_part = parts[-1].strip()
        # Check if last part looks like a brewery (contains "Bryghus", "Brewing", or is capitalized)
        if (
            "Bryghus" in last_part
            or "Brewing" in last_part
            or (last_part[0].isupper() and len(last_part) > MIN_BREWERY_NAME_LENGTH)
        ):
            # Remove brewery from end and join remaining parts
            clean_title = " - ".join(parts[:-1]).strip()
            return last_part, clean_title

    # Pattern 2: Brewery at the BEGINNING - "Brewery Name Beer Name"
    # This matches ØL2GO format "Fanø Bryghus Red Wedding 2025"
    match = re.match(
        r"^([A-ZØÆÅ][a-zøæåØÆÅ\s&.]+?(?:Bryghus|Brewing|Brewery))\s+(.+)$", title, re.IGNORECASE
    )
    if match:
        return match.group(1).strip(), match.group(2).strip()

    # Pattern 3: Simple dash separation "Brewery - Beer"
    match = re.match(r"^([^-]+)\s*-\s*(.+)$", title)
    if match:
        potential_brewery = match.group(1).strip()
        remaining_title = match.group(2).strip()

        # Check if potential brewery looks like a brewery name
        if len(potential_brewery) > MIN_BREWERY_NAME_LENGTH and (
            potential_brewery[0].isupper()
            or "Bryghus" in potential_brewery
            or "Brewing" in potential_brewery
        ):
            return potential_brewery, remaining_title

    # If no pattern matches, return empty brewery
    return "", title


def extract_type_from_agoodcase_title(title):
    """Extract beer type from 'A good case' shop title format

    Pattern: "Beer Name - [percentage]% Type"
    Examples:
    - "Lardy Dardy - Session IPA" → ("Lardy Dardy", "Session IPA")
    - "Easy Rider - American Pale Ale" → ("Easy Rider", "American Pale Ale")
    - "Julebryg 2024 - 6% Jule Ale" → ("Julebryg 2024", "Jule Ale")

    Args:
        title (str): Beer title from A good case shop

    Returns:
        tuple: (clean_title, beer_type)
    """
    # Pattern: "Name - [optional: X% or X,X%] Type"
    # Match everything after the last dash, optionally stripping percentage
    match = re.match(r"^(.+?)\s*-\s*(?:\d+[,.]?\d*%\s*)?(.+)$", title)

    if match:
        clean_name = match.group(1).strip()
        beer_type = match.group(2).strip()
        return clean_name, beer_type

    # If no match, return original title and empty type
    return title, ""


def process_beer_to_db(conn, beer, shop_id):
    """Insert/update a beer in database

    Args:
        conn: Database connection
        beer (dict): Beer data in standard format
        shop_id (int): Shop ID
    """
    # Skip non-beers
    if is_taste_box_or_gift_card(beer):
        return

    # Normalize the beer title (remove quotes, etc.)
    normalized_title = normalize_beer_title(beer["title"])

    # For "A good case" shop, extract type from title if not already set
    beer_type = beer["type"]
    if beer["shop"] == "A good case" and (" - " in normalized_title):
        # Try to extract type from title
        clean_title_candidate, extracted_type = extract_type_from_agoodcase_title(normalized_title)
        if extracted_type:
            normalized_title = clean_title_candidate
            beer_type = extracted_type

    # Extract brewery name (from vendor field or title)
    brewery_name, clean_title = extract_brewery_from_title(normalized_title, beer["vendor"])

    # Upsert brewery
    brewery_id = upsert_brewery(conn, brewery_name)

    # Upsert beer (dedup by brewery_id+title)
    beer_id = upsert_beer(conn, brewery_id, clean_title, beer_type)

    # Upsert listing (shop-beer relationship)
    listing_id = upsert_listing(conn, beer_id, shop_id, beer["id"], beer["url"])

    # Track price (only if changed)
    if beer["price"] is not None and beer["price"] != "N/A":
        insert_price_if_changed(
            conn, listing_id, beer["price"], beer["compare_at_price"], beer["created_at"]
        )

    # Track availability (only if changed)
    insert_availability_if_changed(conn, listing_id, beer["available"], beer["created_at"])


def prepare():
    """Process cached data and populate database"""
    # Initialize database if not exists
    db_path = get_db_path()
    if not Path(db_path).exists():
        print(f"Initializing database at {db_path}...")
        init_database(db_path)

    # Load cache.json
    cache_file = get_cache_file()
    if not Path(cache_file).exists():
        print("Error: Cache file not found. Run beer-scrape first.")
        sys.exit(1)

    with get_db_connection(db_path) as conn:
        # Create scrape run record
        run_id = start_scrape_run(conn)
        total_beers = 0

        try:
            # Process WooCommerce shops
            for shop_url, shop_name in WOOCOMMERCE_SHOPS.items():
                print(f"Processing {shop_name}...")
                shop_id = upsert_shop(conn, shop_name, shop_url, "woocommerce")
                products = load_shop_cache(cache_file, shop_name)

                for product in products:
                    beer = convert_woocommerce_to_standard(product, shop_name)
                    process_beer_to_db(conn, beer, shop_id)
                    total_beers += 1

            # Process Shopify shops
            for shop_url, shop_name in SHOPIFY_SHOPS.items():
                print(f"Processing {shop_name}...")
                shop_id = upsert_shop(conn, shop_name, shop_url, "shopify")
                products = load_shop_cache(cache_file, shop_name)

                for product in products:
                    beer = convert_shopify_to_standard(product, shop_name, shop_url)
                    process_beer_to_db(conn, beer, shop_id)
                    total_beers += 1

            # Complete scrape run
            complete_scrape_run(conn, run_id, total_beers)
            print(f"\nProcessed {total_beers} products successfully!")

        except Exception as e:
            fail_scrape_run(conn, run_id, str(e))
            print(f"\nError during processing: {e}")
            raise


def history(args):
    """Show price/availability history for a beer"""
    db_path = get_db_path()

    if not Path(db_path).exists():
        print("Error: Database not found. Run beer-scrape and beer-prepare first.")
        sys.exit(1)

    with get_db_connection(db_path) as conn:
        # Find beer by query
        if args.query:
            matches = search_beers(conn, args.query)
            if not matches:
                print(f"\nNo beer found matching '{args.query}'\n")
                return

            if len(matches) > 1 and not args.beer_id:
                print(f"\nFound {len(matches)} matching beers. Please specify --beer-id:\n")
                for beer in matches[:MAX_SEARCH_RESULTS_DISPLAY]:
                    print(f"  ID {beer['id']}: {beer['vendor']} - {beer['title']} ({beer['shop']})")
                if len(matches) > MAX_SEARCH_RESULTS_DISPLAY:
                    print(f"  ... and {len(matches) - MAX_SEARCH_RESULTS_DISPLAY} more")
                return

            beer_id = int(args.beer_id) if args.beer_id else int(matches[0]["id"])
        elif args.beer_id:
            beer_id = int(args.beer_id)
        else:
            print("Error: Either --query or --beer-id is required")
            sys.exit(1)

        # Get price history
        days = args.days if hasattr(args, "days") and args.days else 30
        shop_id = None  # Could add --shop-id filter if needed

        price_hist = get_price_history(conn, beer_id, shop_id, days)
        avail_hist = get_availability_history(conn, beer_id, shop_id, days)

        if not price_hist and not avail_hist:
            print(f"\nNo history found for beer ID {beer_id}\n")
            return

        print(f"\nHistory for Beer ID {beer_id} (last {days} days):\n")

        if price_hist:
            print("Price History:")
            print(tabulate(price_hist, headers="keys", tablefmt="grid"))
            print()

        if avail_hist:
            avail_formatted = [
                {
                    "shop_name": row["shop_name"],
                    "available": "Yes" if row["available"] else "No",
                    "observed_at": row["observed_at"],
                }
                for row in avail_hist
            ]
            print("Availability History:")
            print(tabulate(avail_formatted, headers="keys", tablefmt="grid"))
            print()


def trending(args):
    """Show trending beers (new or restocked)"""
    db_path = get_db_path()

    if not Path(db_path).exists():
        print("Error: Database not found. Run beer-scrape and beer-prepare first.")
        sys.exit(1)

    trend_type = args.type if hasattr(args, "type") and args.type else "new"
    since = args.since if hasattr(args, "since") and args.since else "7 days ago"

    # Parse since date
    if "days ago" in since:
        days = int(since.split()[0])
        since_date = (datetime.now(pytz.utc) - timedelta(days=days)).isoformat()
    elif "day ago" in since:
        since_date = (datetime.now(pytz.utc) - timedelta(days=1)).isoformat()
    else:
        # Assume ISO format date
        since_date = since

    with get_db_connection(db_path) as conn:
        if trend_type == "new":
            beers = get_new_beers(conn, since_date)
            print(f"\nNew Beers (since {since}):\n")
            if beers:
                print(tabulate(beers, headers="keys", tablefmt="grid"))
            else:
                print("No new beers found in this period.")
            print()

        elif trend_type == "restocked":
            beers = get_newly_available_beers(conn, since_date)
            print(f"\nRestocked Beers (since {since}):\n")
            if beers:
                print(tabulate(beers, headers="keys", tablefmt="grid"))
            else:
                print("No restocked beers found in this period.")
            print()

        else:
            print(f"Unknown trend type: {trend_type}. Use 'new' or 'restocked'.")


def cleanup():
    """Clean up data files"""
    files_to_remove = [get_csv_file(), get_cache_file(), get_db_path()]

    for file in files_to_remove:
        try:
            Path(file).unlink()
            print(f"Removed {Path(file).name}")
        except FileNotFoundError:
            pass  # File doesn't exist, skip silently


def main():
    """Main entry point for command-line interface"""
    # Get the script name from sys.argv[0]
    script_name = Path(sys.argv[0]).name

    # Extract the command from the script name
    if script_name.startswith("beer-"):
        command = script_name[5:].replace(".cmd", "")  # Remove .cmd extension for Windows
    else:
        # Handle the case when called with `uv run search`
        command = sys.argv[1] if len(sys.argv) > 1 else ""

    if command == "list":
        # Create parser for list command
        parser = argparse.ArgumentParser(description="List beers with optional filtering")
        parser.add_argument(
            "--vendor", help="Filter by vendor name (case-insensitive partial match)"
        )
        parser.add_argument("--type", help="Filter by beer type (case-insensitive partial match)")
        parser.add_argument("--shop", help="Filter by shop name (case-insensitive partial match)")
        parser.add_argument("--min-price", type=float, help="Filter by minimum price")
        parser.add_argument("--max-price", type=float, help="Filter by maximum price")
        parser.add_argument(
            "--available",
            type=lambda x: x.lower() == "true",
            help="Filter by availability (true/false)",
        )
        parser.add_argument("--limit", type=int, help="Limit number of results")
        parser.add_argument(
            "--sort-by",
            choices=["price", "name", "vendor", "type", "shop", "created_at"],
            default="price",
            help="Sort results by field (default: price)",
        )
        parser.add_argument(
            "--sort-order",
            choices=["asc", "desc"],
            default="asc",
            help="Sort order: asc (ascending) or desc (descending) (default: asc)",
        )
        parser.add_argument("--created-after", help="Filter by created_at date (ISO format)")

        # Parse args, but use the original sys.argv without the command part
        args = parser.parse_args(sys.argv[1:])
        list_beers(args)
    elif command == "search":
        if len(sys.argv) < MIN_ARGV_LENGTH_FOR_SEARCH:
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
    elif command == "history":
        parser = argparse.ArgumentParser(description="Show beer price/availability history")
        parser.add_argument("--query", help="Search for beer by name or vendor")
        parser.add_argument("--beer-id", help="Specific beer ID to show history for")
        parser.add_argument(
            "--days", type=int, default=30, help="Number of days to look back (default: 30)"
        )
        args = parser.parse_args(sys.argv[1:])
        history(args)
    elif command == "trending":
        parser = argparse.ArgumentParser(description="Show trending beers")
        parser.add_argument(
            "--type",
            choices=["new", "restocked"],
            default="new",
            help="Type of trending beers (default: new)",
        )
        parser.add_argument(
            "--since",
            default="7 days ago",
            help="Time period to look back (e.g., '7 days ago', '2025-12-01')",
        )
        args = parser.parse_args(sys.argv[1:])
        trending(args)
    else:
        print_usage()
        sys.exit(1)


if __name__ == "__main__":
    main()
