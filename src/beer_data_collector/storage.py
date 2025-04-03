import os
import csv
import json
from datetime import datetime, timezone
from beer_data_collector.data_extractor import extract_beer_type, extract_vendor_from_title
from beer_data_collector.data_filter import is_taste_box_or_gift_card

def extract_csv_fields(product):
    """Extract fields for CSV storage from raw Shopify data"""
    # Skip taste boxes, gift cards, and gift boxes
    if is_taste_box_or_gift_card(product):
        return None
        
    # Extract vendor and clean title
    vendor, title = extract_vendor_from_title(product["title"], product["shop"])
    if not vendor:
        vendor = product.get("vendor", "")
    
    # Convert prices to float
    try:
        price_float = float(product["price"])
    except (ValueError, TypeError):
        price_float = None
        
    try:
        compare_price_float = float(product["compare_at_price"]) if product["compare_at_price"] else None
    except (ValueError, TypeError):
        compare_price_float = None
    
    # Extract beer type
    beer_type = extract_beer_type(product)
    
    # Use existing created_at date if present, otherwise set to current time
    created_at = product.get("created_at", datetime.now(timezone.utc).isoformat())
    
    return {
        "id": product["id"],
        "title": title,
        "vendor": vendor,  # Use extracted vendor
        "type": beer_type,
        "price": price_float if price_float is not None else "N/A",
        "compare_at_price": compare_price_float if compare_price_float is not None else "N/A",
        "available": product["available"],
        "url": product["url"],
        "shop": product["shop"],
        "created_at": created_at
    }

def write_to_csv(products, filename):
    """Write clean beer data to CSV file"""
    # Check if file exists to preserve created_at dates for existing beers
    existing_beers = {}
    if os.path.exists(filename):
        with open(filename, "r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing_beers[row["id"]] = row
    
    # Convert products to CSV format
    csv_beers = []
    for product in products:
        beer = extract_csv_fields(product)
        if beer:
            # If beer already exists, preserve its created_at date
            if beer["id"] in existing_beers and "created_at" in existing_beers[beer["id"]]:
                beer["created_at"] = existing_beers[beer["id"]]["created_at"]
            csv_beers.append(beer)
    
    # Merge with existing beers instead of overwriting
    all_beers = {}
    for beer in existing_beers.values():
        all_beers[beer["id"]] = beer
    
    for beer in csv_beers:
        all_beers[beer["id"]] = beer
    
    # Write to CSV
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with open(filename, "w", newline="", encoding="utf-8") as f:
        if not all_beers:
            return
            
        writer = csv.DictWriter(f, fieldnames=list(next(iter(all_beers.values())).keys()))
        writer.writeheader()
        writer.writerows(all_beers.values())

def merge_beer_data(existing_beers, new_beers):
    """Merge existing and new beer data"""
    beer_dict = {}
    
    # Add existing beers to dictionary
    for beer in existing_beers:
        beer_dict[str(beer["id"])] = beer
    
    # Update/add new beers
    for beer in new_beers:
        beer_dict[str(beer["id"])] = beer
    
    return list(beer_dict.values())

def find_beer_in_csv(query, csv_file):
    """Find beers in CSV file matching query"""
    if not os.path.exists(csv_file):
        return []
        
    matches = []
    with open(csv_file, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if query.lower() in row["title"].lower() or query.lower() in row["vendor"].lower():
                matches.append(row)
    
    return matches

def load_all_beers_from_csv(csv_file):
    """Load all beers from CSV file
    
    Args:
        csv_file (str): Path to CSV file
        
    Returns:
        list: List of beer dictionaries
    """
    if not os.path.exists(csv_file):
        return []
        
    beers = []
    with open(csv_file, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Convert string 'True'/'False' to boolean for available field
            if "available" in row:
                row["available"] = row["available"].lower() == "true"
            beers.append(row)
    
    return beers

def get_cache_file():
    return os.path.join(os.getcwd(), "cache.json")

def get_csv_file():
    return os.path.join(os.getcwd(), "beers.csv")


def load_cached_data(cache_file):
    """Load cached data for a shop if it exists and is not expired
    
    Args:
        cache_file (str): Path to cache file
    """
    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            cached_data = json.load(f)
        return cached_data, None
    except (FileNotFoundError, json.JSONDecodeError):
        # Return empty dict if file doesn't exist or is invalid
        return {}, None


def load_shop_cache(cache_file, shop_name):
    """Load cached data for a shop if it exists and is not expired
    
    Args:
        cache_file (str): Path to cache file
        shop_name (str): Name of the shop
    """
    cache, _ = load_cached_data(cache_file)

    shop_data = cache.get(shop_name, {"timestamp": None, "products": []})

    return shop_data["products"]


def save_cached_data(cache_file, cached_data, shop_name, products):
    """Save shop data to cache file
    
    Args:
        cache_file (str): Path to cache file
        cached_data (dict): Existing cache data
        shop_name (str): Name of the shop
        products (list): Product data to cache
    """
    # Update cache with new data and timestamp
    cached_data[shop_name] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "products": products
    }
    
    try:
        os.makedirs(os.path.dirname(cache_file), exist_ok=True)
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(cached_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Warning: Failed to update cache file: {e}")