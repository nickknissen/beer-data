import json
from datetime import UTC, datetime

import requests

from beer_data_collector.data_extractor import extract_beer_type, extract_vendor_from_title
from beer_data_collector.storage import get_cache_file, load_cached_data, save_cached_data

# HTTP status codes
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429

# Title parsing constants
SPLIT_PARTS_TWO = 2


def cached_shopify_data(shop_url, shop_name):
    """Cache Shopify data for a shop"""

    cached_data, _ = load_cached_data(get_cache_file())

    # Try to get products for this shop from cache
    shop_products = cached_data.get(shop_name, {}).get("products", None)
    if shop_products is not None:
        return shop_products

    products = fetch_shopify_data(shop_url, shop_name)

    save_cached_data(get_cache_file(), cached_data, shop_name, products)
    return products


def fetch_shopify_data(shop_url, shop_name):
    """Fetch data from a Shopify store

    Args:
        shop_url (str): Base URL of the Shopify store
        shop_name (str): Name of the shop for caching purposes

    Returns:
        list: List of product dictionaries
    """

    print(f"Fetching data from {shop_name}...")
    products = []
    page = 1

    headers = {"User-Agent": "@nickknissen/beer-data-collector"}

    while True:
        try:
            url = f"{shop_url}/products.json?limit=250&page={page}"
            response = requests.get(url, headers=headers)

            if response.status_code == HTTP_TOO_MANY_REQUESTS:
                print(f"Rate limit exceeded for {shop_name}")
                print("Response headers:")
                print(json.dumps(dict(response.headers), indent=2))
                break
            if response.status_code != HTTP_OK:
                print(f"Error fetching data from {shop_name}: {response.status_code}")
                break

            data = response.json()
            if not data.get("products"):
                break

            products.extend(data["products"])
            page += 1

        except requests.exceptions.RequestException as e:
            has_response = hasattr(e.response, "status_code")
            if has_response and e.response.status_code == HTTP_TOO_MANY_REQUESTS:
                print(f"Rate limit exceeded for {shop_name}")
                print("Response headers:")
                print(json.dumps(dict(e.response.headers), indent=2))
            else:
                print(f"Error fetching data from {shop_name}: {e}")
            break
        except ValueError as e:
            print(f"Error parsing JSON from {shop_name}: {e}")
            print(f"Response: {response.text}")
            break

    return products


def convert_shopify_to_standard(product, shop_name, shop_url):
    """Convert Shopify product data to standard format

    Args:
        product (dict): Raw Shopify product data
        shop_name (str): Name of the shop

    Returns:
        dict: Product data in standard format
    """
    # Extract vendor and clean title
    vendor, title = extract_vendor_from_title(product["title"], shop_name)

    if vendor is None:
        vendor = ""
    if shop_name == "Hos Rune":
        vendor = product["vendor"] or ""
    if shop_name == "Brygshoppen":
        vendor = product["vendor"] or ""
    if shop_name == "A good case":
        parts = title.split("-")
        if len(parts) == SPLIT_PARTS_TWO:
            title = parts[0].strip()
            product["product_type"] = parts[1].strip()

    # Get created_at date from Shopify product data
    created_at = product.get("created_at", None)
    if not created_at:
        created_at = datetime.now(UTC).isoformat()

    return {
        "id": product["id"],
        "title": title,
        "vendor": vendor,
        "type": product["product_type"],
        "price": float(product["variants"][0]["price"]),
        "compare_at_price": float(product["variants"][0]["compare_at_price"])
        if product["variants"][0]["compare_at_price"]
        else None,
        "available": product["variants"][0]["available"],
        "url": f"{shop_url}/products/{product['handle']}",
        "shop": shop_name,
        "created_at": created_at,
    }


def cached_woocommerce_data(shop_url, shop_name):
    """Cache WooCommerce data for a shop"""

    cached_data, shop_products = load_cached_data(get_cache_file())

    # Try to get products for this shop from cache
    shop_products = cached_data.get(shop_name, {}).get("products", None)
    if shop_products is not None:
        return shop_products

    products = fetch_woocommerce_data(shop_url, shop_name)

    save_cached_data(get_cache_file(), cached_data, shop_name, products)
    return products


def fetch_woocommerce_data(shop_url, shop_name):
    """Fetch data from a WooCommerce store using the public REST API

    Args:
        shop_url (str): Base URL of the WooCommerce store (e.g., https://example.com)
        shop_name (str): Name of the shop for caching purposes

    Returns:
        list: List of raw product dictionaries from WooCommerce
    """
    # Initialize variables
    products = []
    page = 1
    per_page = 100
    headers = {"User-Agent": "@nickknissen/beer-data-collector"}

    while True:
        # WooCommerce public REST API endpoint
        url = f"{shop_url}/wp-json/wc/store/v1/products"
        params = {
            "page": page,
            "per_page": per_page,
            "orderby": "date",  # Sort by date to ensure consistent pagination
            "order": "desc",  # Newest first
        }

        try:
            print(f"Fetching page {page} from {shop_name} ({url})...")
            response = requests.get(url, headers=headers, params=params)

            if response.status_code != HTTP_OK:
                print(f"Error fetching data from {shop_name}: HTTP {response.status_code}")
                print(f"Response: {response.text}")
                break

            # Process products
            woo_products = response.json()
            if not woo_products:
                break

            # Store raw WooCommerce data
            products.extend(woo_products)
            print(f"Found {len(woo_products)} products on page {page}")

            if len(woo_products) < per_page:
                break

            page += 1

        except requests.exceptions.RequestException as e:
            has_response = hasattr(e.response, "status_code")
            if has_response and e.response.status_code == HTTP_TOO_MANY_REQUESTS:
                print(f"Rate limit exceeded for {shop_name}")
                print("Response headers:")
                print(json.dumps(dict(e.response.headers), indent=2))
            else:
                print(f"Error fetching data from {shop_name}: {e}")
            break
        except ValueError as e:
            print(f"Error parsing JSON from {shop_name}: {e}")
            print(f"Response: {response.text}")
            break

    print(f"Total products found for {shop_name}: {len(products)}")

    return products


def convert_woocommerce_to_standard(product, shop_name):
    """Convert WooCommerce product data to standard format

    Args:
        product (dict): Raw WooCommerce product data
        shop_name (str): Name of the shop

    Returns:
        dict: Product data in standard format
    """

    # Extract beer type from attributes
    beer_type = ""
    if "attributes" in product:
        for attr in product["attributes"]:
            if (
                attr.get("taxonomy") is not None
                and attr.get("taxonomy", "").lower() == "pa_oeltype"
                and attr.get("terms")
            ):
                beer_type = attr["terms"][0]["name"]
                break

    # Extract type from title as fallback using shop-specific rules
    if not beer_type:
        # Extract beer type
        # Create a product dictionary with the required fields for extract_beer_type
        temp_product = {
            "shop": shop_name,
            "title": product["name"],
            "product_type": beer_type if beer_type else "",
        }
        beer_type = extract_beer_type(temp_product, product.get("tags", []))

    # Get created_at date from WooCommerce product data or use current time
    created_at = product.get("date_created", None)
    if not created_at:
        created_at = datetime.now(UTC).isoformat()
    # Convert WooCommerce format to match Shopify format
    vendor, clean_title = extract_vendor_from_title(product["name"], shop_name)

    return {
        "id": product["id"],
        "title": clean_title,
        "vendor": vendor or "",  # Use extracted vendor or empty string
        "type": beer_type,
        "price": int(product["prices"]["price"]) / 100,
        "compare_at_price": int(product["prices"]["regular_price"]) / 100
        if product["prices"]["regular_price"] != product["prices"]["price"]
        else None,
        "available": product["is_in_stock"],
        "shop": shop_name,
        "url": product["permalink"],
        "created_at": created_at,
    }
