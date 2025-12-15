from beer_data_collector.database import normalize_brewery_name


def upsert_brewery(conn, brewery_name):
    """Insert or update brewery, return brewery_id

    Args:
        conn (sqlite3.Connection): Database connection
        brewery_name (str): Brewery name

    Returns:
        int: brewery_id or None if brewery_name is empty
    """
    if not brewery_name or not brewery_name.strip():
        return None

    brewery_name = brewery_name.strip()
    normalized = normalize_brewery_name(brewery_name)

    # First check if there's an alias for this name
    row = conn.execute(
        "SELECT brewery_id FROM brewery_aliases WHERE normalized_alias = ?", (normalized,)
    ).fetchone()

    if row:
        return row["brewery_id"]

    # Check if brewery exists
    row = conn.execute(
        "SELECT brewery_id FROM breweries WHERE normalized_name = ?", (normalized,)
    ).fetchone()

    if row:
        return row["brewery_id"]

    # Insert new brewery
    cursor = conn.execute(
        "INSERT INTO breweries (name, normalized_name) VALUES (?, ?)", (brewery_name, normalized)
    )

    return cursor.lastrowid


def add_brewery_alias(conn, brewery_id, alias):
    """Add an alias for a brewery

    Args:
        conn (sqlite3.Connection): Database connection
        brewery_id (int): Brewery ID
        alias (str): Alias name
    """
    normalized = normalize_brewery_name(alias)

    conn.execute(
        "INSERT OR IGNORE INTO brewery_aliases (brewery_id, alias, normalized_alias) "
        "VALUES (?, ?, ?)",
        (brewery_id, alias, normalized),
    )


def upsert_shop(conn, shop_name, shop_url, platform):
    """Insert or update shop, return shop_id

    Args:
        conn (sqlite3.Connection): Database connection
        shop_name (str): Name of the shop
        shop_url (str): URL of the shop
        platform (str): Platform type ('shopify' or 'woocommerce')

    Returns:
        int: shop_id
    """
    conn.execute(
        "INSERT OR IGNORE INTO shops (shop_name, shop_url, platform) VALUES (?, ?, ?)",
        (shop_name, shop_url, platform),
    )

    # Get shop_id
    row = conn.execute("SELECT shop_id FROM shops WHERE shop_name = ?", (shop_name,)).fetchone()

    return row["shop_id"]


def upsert_beer(conn, brewery_id, title, beer_type):
    """Insert or update beer, return beer_id

    Args:
        conn (sqlite3.Connection): Database connection
        brewery_id (int): Brewery ID (can be None for unknown brewery)
        title (str): Beer title
        beer_type (str): Beer type/style

    Returns:
        int: beer_id
    """
    cursor = conn.execute(
        "INSERT OR IGNORE INTO beers (brewery_id, title, type, first_seen_at, last_seen_at) "
        "VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
        (brewery_id, title, beer_type),
    )

    if cursor.rowcount == 0:
        # Beer exists, update last_seen_at
        if brewery_id is None:
            conn.execute(
                "UPDATE beers SET last_seen_at = CURRENT_TIMESTAMP WHERE brewery_id IS NULL AND title = ?",
                (title,),
            )
        else:
            conn.execute(
                "UPDATE beers SET last_seen_at = CURRENT_TIMESTAMP WHERE brewery_id = ? AND title = ?",
                (brewery_id, title),
            )

    # Get beer_id
    if brewery_id is None:
        row = conn.execute(
            "SELECT beer_id FROM beers WHERE brewery_id IS NULL AND title = ?", (title,)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT beer_id FROM beers WHERE brewery_id = ? AND title = ?", (brewery_id, title)
        ).fetchone()

    return row["beer_id"]


def upsert_listing(conn, beer_id, shop_id, shop_product_id, url):
    """Insert or update beer shop listing, return listing_id

    Args:
        conn (sqlite3.Connection): Database connection
        beer_id (int): Beer ID
        shop_id (int): Shop ID
        shop_product_id (str): Original product ID from shop API
        url (str): Product URL

    Returns:
        int: listing_id
    """
    cursor = conn.execute(
        "INSERT OR IGNORE INTO beer_shop_listings "
        "(beer_id, shop_id, shop_product_id, url, first_listed_at, last_seen_at) "
        "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
        (beer_id, shop_id, str(shop_product_id), url),
    )

    if cursor.rowcount == 0:
        # Listing exists, update last_seen_at and URL (in case it changed)
        conn.execute(
            "UPDATE beer_shop_listings SET last_seen_at = CURRENT_TIMESTAMP, url = ? "
            "WHERE shop_id = ? AND shop_product_id = ?",
            (url, shop_id, str(shop_product_id)),
        )

    # Get listing_id
    row = conn.execute(
        "SELECT listing_id FROM beer_shop_listings WHERE shop_id = ? AND shop_product_id = ?",
        (shop_id, str(shop_product_id)),
    ).fetchone()

    return row["listing_id"]


def get_latest_price(conn, listing_id):
    """Get the latest price for a listing

    Args:
        conn (sqlite3.Connection): Database connection
        listing_id (int): Listing ID

    Returns:
        dict: Dictionary with 'price' and 'compare_at_price' keys, or None if no history
    """
    row = conn.execute(
        "SELECT price, compare_at_price FROM price_history "
        "WHERE listing_id = ? ORDER BY observed_at DESC LIMIT 1",
        (listing_id,),
    ).fetchone()

    if row:
        return {"price": row["price"], "compare_at_price": row["compare_at_price"]}
    return None


def insert_price_if_changed(conn, listing_id, price, compare_at_price, observed_at):
    """Insert price history only if price changed

    Args:
        conn (sqlite3.Connection): Database connection
        listing_id (int): Listing ID
        price (float): Current price
        compare_at_price (float): Compare at price (original price)
        observed_at (str): ISO format timestamp when price was observed
    """
    latest = get_latest_price(conn, listing_id)

    # Convert None to None for comparison
    compare_price = compare_at_price if compare_at_price is not None else None

    # Insert if no history or if price changed
    if latest is None or latest["price"] != price or latest["compare_at_price"] != compare_price:
        conn.execute(
            "INSERT INTO price_history (listing_id, price, compare_at_price, observed_at) "
            "VALUES (?, ?, ?, ?)",
            (listing_id, price, compare_price, observed_at),
        )


def get_latest_availability(conn, listing_id):
    """Get the latest availability status for a listing

    Args:
        conn (sqlite3.Connection): Database connection
        listing_id (int): Listing ID

    Returns:
        bool: Availability status, or None if no history
    """
    row = conn.execute(
        "SELECT available FROM availability_history "
        "WHERE listing_id = ? ORDER BY observed_at DESC LIMIT 1",
        (listing_id,),
    ).fetchone()

    if row:
        return bool(row["available"])
    return None


def insert_availability_if_changed(conn, listing_id, available, observed_at):
    """Insert availability history only if availability changed

    Args:
        conn (sqlite3.Connection): Database connection
        listing_id (int): Listing ID
        available (bool): Availability status
        observed_at (str): ISO format timestamp when availability was observed
    """
    latest = get_latest_availability(conn, listing_id)

    # Insert if no history or if availability changed
    if latest is None or latest != available:
        conn.execute(
            "INSERT INTO availability_history (listing_id, available, observed_at) "
            "VALUES (?, ?, ?)",
            (listing_id, int(available), observed_at),
        )


def start_scrape_run(conn):
    """Create a new scrape run record

    Args:
        conn (sqlite3.Connection): Database connection

    Returns:
        int: run_id
    """
    cursor = conn.execute("INSERT INTO scrape_runs (status) VALUES ('running')")
    return cursor.lastrowid


def complete_scrape_run(conn, run_id, beers_processed):
    """Mark a scrape run as completed

    Args:
        conn (sqlite3.Connection): Database connection
        run_id (int): Run ID
        beers_processed (int): Number of beers processed
    """
    conn.execute(
        "UPDATE scrape_runs SET completed_at = CURRENT_TIMESTAMP, "
        "status = 'completed', beers_processed = ? WHERE run_id = ?",
        (beers_processed, run_id),
    )


def fail_scrape_run(conn, run_id, error_message):
    """Mark a scrape run as failed

    Args:
        conn (sqlite3.Connection): Database connection
        run_id (int): Run ID
        error_message (str): Error message
    """
    conn.execute(
        "UPDATE scrape_runs SET status = 'failed', notes = ? WHERE run_id = ?",
        (error_message, run_id),
    )
