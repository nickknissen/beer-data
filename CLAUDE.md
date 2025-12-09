# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Beer Data Collector - A Python CLI tool that scrapes beer product data from Danish beer webshops (both Shopify and WooCommerce stores), caches the data, and provides search/filtering capabilities.

## Environment

- **Platform**: Windows (use PowerShell, not bash)
- **Python**: 3.13+
- **Package Manager**: uv (not pip or poetry)

## Common Commands

### Installation & Setup
```bash
# Install dependencies
uv sync
```

### Running the Application
The project provides multiple CLI commands via entry points:

```bash
# Scrape data from all shops and cache it
beer-scrape

# Process cached data and create CSV
beer-prepare

# Search for beers
beer-search <query>

# List beers with filtering
beer-list [--vendor <name>] [--type <type>] [--shop <shop>] [--min-price <price>] [--max-price <price>] [--available true|false] [--limit <n>] [--sort-by price|name|vendor|type|shop|created_at] [--sort-order asc|desc] [--created-after <ISO-date>]

# Clean up cache and CSV files
beer-cleanup
```

### Development Workflow
1. Run `beer-scrape` to fetch fresh data from all configured shops
2. Run `beer-prepare` to process cached data into a unified CSV format
3. Use `beer-search` or `beer-list` to query the data

## Architecture

### Data Flow
1. **Scraping** (`data_collector.py`): Fetches raw product data from Shopify/WooCommerce APIs
2. **Caching** (`storage.py`): Stores raw API responses in `cache.json` with timestamps
3. **Transformation** (`data_collector.py`): Converts platform-specific data to standard format
4. **Extraction** (`data_extractor.py`): Extracts vendor names and beer types from product titles using shop-specific rules
5. **Filtering** (`data_filter.py`): Removes non-beer products (gift boxes, taste sets, multi-packs, accessories)
6. **Storage** (`storage.py`): Writes unified data to `beers.csv`

### Key Components

**console.py**: CLI entry point and command routing. Defines shop configurations in three dictionaries:
- `SHOPIFY_SHOPS`: Shopify-based stores
- `WOOCOMMERCE_SHOPS`: WooCommerce-based stores
- `UNKNOWN_SHOPS`: Stores with unknown platforms (not yet implemented)

**data_collector.py**: Platform-specific data fetching and conversion
- `fetch_shopify_data()`: Paginated fetching from `/products.json`
- `fetch_woocommerce_data()`: Paginated fetching from WooCommerce Store API
- `convert_shopify_to_standard()`: Normalizes Shopify data
- `convert_woocommerce_to_standard()`: Normalizes WooCommerce data
- Handles rate limiting (HTTP 429 responses)

**data_extractor.py**: Shop-specific title parsing
- `extract_vendor_from_title()`: Extracts brewery/vendor name based on shop-specific title formats
- `extract_beer_type()`: Extracts beer style/type from titles, tags, or attributes

**data_filter.py**: Product filtering logic
- `is_taste_box_or_gift_card()`: Identifies non-beer products to exclude from final dataset

**storage.py**: Caching and CSV management
- Maintains `cache.json` with per-shop timestamps and raw product data
- Writes `beers.csv` with unified product data
- Preserves `created_at` dates across scraping runs

### Shop-Specific Parsing Rules

Each shop has unique title formats. Key patterns:
- **A good case**: "Vendor - Title - Type" format
- **Billig Specialøl, Ølbiksen, The beer hive, ØL2GO**: "Vendor – Title" with en-dash separator
- **Beer shoppen**: Type in parentheses "(Type / ABV% / Size)"
- **Hos Rune, Brygshoppen**: Uses `product.vendor` field directly

### Standard Data Format

All products are normalized to:
```python
{
    "id": int,
    "title": str,
    "vendor": str,        # Brewery/producer name
    "type": str,          # Beer style
    "price": float,
    "compare_at_price": float | None,
    "available": bool,
    "url": str,
    "shop": str,
    "created_at": str     # ISO format timestamp
}
```

## Adding New Shops

1. Determine platform (Shopify or WooCommerce)
2. Add entry to appropriate shop dictionary in `console.py`
3. If shop has unique title format, add parsing rules to `data_extractor.py`
4. Test with `beer-scrape` and `beer-prepare`

## Notes

- UTF-8 encoding is explicitly set for console output to handle Danish characters
- Cache preserves `created_at` dates to track when products first appeared
- Rate limiting is detected but not automatically retried
- The project filters out gift sets, multi-packs, and accessories to focus on individual beer products
