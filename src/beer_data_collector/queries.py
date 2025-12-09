def search_beers(conn, query="", filters=None):
    """Search beers with current price/availability

    Args:
        conn (sqlite3.Connection): Database connection
        query (str): Search query for title or vendor
        filters (dict): Optional filters (shop, min_price, max_price, available,
            type, vendor, created_after, limit, sort_by, sort_order)

    Returns:
        list[dict]: List of beer dictionaries
    """
    if filters is None:
        filters = {}

    sql = """
        SELECT
            b.beer_id as id,
            b.title,
            br.name as vendor,
            b.type,
            s.shop_name as shop,
            bsl.url,
            ph.price,
            ph.compare_at_price,
            ah.available,
            b.first_seen_at as created_at
        FROM beers b
        LEFT JOIN breweries br ON b.brewery_id = br.brewery_id
        JOIN beer_shop_listings bsl ON b.beer_id = bsl.beer_id
        JOIN shops s ON bsl.shop_id = s.shop_id
        -- Get latest price
        LEFT JOIN (
            SELECT listing_id, price, compare_at_price
            FROM price_history
            WHERE (listing_id, observed_at) IN (
                SELECT listing_id, MAX(observed_at)
                FROM price_history
                GROUP BY listing_id
            )
        ) ph ON bsl.listing_id = ph.listing_id
        -- Get latest availability
        LEFT JOIN (
            SELECT listing_id, available
            FROM availability_history
            WHERE (listing_id, observed_at) IN (
                SELECT listing_id, MAX(observed_at)
                FROM availability_history
                GROUP BY listing_id
            )
        ) ah ON bsl.listing_id = ah.listing_id
        WHERE 1=1
    """

    params = []

    # Apply search query
    if query:
        sql += " AND (b.title LIKE ? OR br.name LIKE ?)"
        params.extend([f"%{query}%", f"%{query}%"])

    # Apply filters
    if filters.get("vendor"):
        sql += " AND br.name LIKE ?"
        params.append(f"%{filters['vendor']}%")

    if filters.get("type"):
        sql += " AND b.type LIKE ?"
        params.append(f"%{filters['type']}%")

    if filters.get("shop"):
        sql += " AND s.shop_name LIKE ?"
        params.append(f"%{filters['shop']}%")

    if filters.get("min_price") is not None:
        sql += " AND ph.price >= ?"
        params.append(filters["min_price"])

    if filters.get("max_price") is not None:
        sql += " AND ph.price <= ?"
        params.append(filters["max_price"])

    if filters.get("available") is not None:
        sql += " AND ah.available = ?"
        params.append(int(filters["available"]))

    if filters.get("created_after"):
        sql += " AND b.first_seen_at >= ?"
        params.append(filters["created_after"])

    # Sorting
    sort_by = filters.get("sort_by", "price")
    sort_order = filters.get("sort_order", "asc").upper()

    sort_column_map = {
        "price": "ph.price",
        "name": "b.title",
        "vendor": "br.name",
        "type": "b.type",
        "shop": "s.shop_name",
        "created_at": "b.first_seen_at",
    }

    sort_column = sort_column_map.get(sort_by, "ph.price")
    sql += f" ORDER BY {sort_column} {sort_order}"

    # Limit
    if filters.get("limit") and filters["limit"] > 0:
        sql += " LIMIT ?"
        params.append(filters["limit"])

    cursor = conn.execute(sql, params)
    results = []
    for row in cursor.fetchall():
        results.append(
            {
                "id": str(row["id"]),
                "title": row["title"],
                "vendor": row["vendor"],
                "type": row["type"] or "",
                "shop": row["shop"],
                "url": row["url"],
                "price": row["price"] if row["price"] is not None else "N/A",
                "compare_at_price": row["compare_at_price"]
                if row["compare_at_price"] is not None
                else "N/A",
                "available": bool(row["available"]) if row["available"] is not None else False,
                "created_at": row["created_at"],
            }
        )

    return results


def get_price_history(conn, beer_id, shop_id=None, days=30):
    """Get price history for a beer

    Args:
        conn (sqlite3.Connection): Database connection
        beer_id (int): Beer ID
        shop_id (int): Optional shop ID to filter by specific shop
        days (int): Number of days to look back

    Returns:
        list[dict]: List of price history records
    """
    sql = """
        SELECT
            s.shop_name,
            ph.price,
            ph.compare_at_price,
            ph.observed_at
        FROM price_history ph
        JOIN beer_shop_listings bsl ON ph.listing_id = bsl.listing_id
        JOIN shops s ON bsl.shop_id = s.shop_id
        WHERE bsl.beer_id = ?
        AND ph.observed_at >= datetime('now', '-' || ? || ' days')
    """
    params = [beer_id, days]

    if shop_id:
        sql += " AND bsl.shop_id = ?"
        params.append(shop_id)

    sql += " ORDER BY ph.observed_at DESC"

    cursor = conn.execute(sql, params)
    return [dict(row) for row in cursor.fetchall()]


def get_availability_history(conn, beer_id, shop_id=None, days=30):
    """Get availability history for a beer

    Args:
        conn (sqlite3.Connection): Database connection
        beer_id (int): Beer ID
        shop_id (int): Optional shop ID to filter by specific shop
        days (int): Number of days to look back

    Returns:
        list[dict]: List of availability history records
    """
    sql = """
        SELECT
            s.shop_name,
            ah.available,
            ah.observed_at
        FROM availability_history ah
        JOIN beer_shop_listings bsl ON ah.listing_id = bsl.listing_id
        JOIN shops s ON bsl.shop_id = s.shop_id
        WHERE bsl.beer_id = ?
        AND ah.observed_at >= datetime('now', '-' || ? || ' days')
    """
    params = [beer_id, days]

    if shop_id:
        sql += " AND bsl.shop_id = ?"
        params.append(shop_id)

    sql += " ORDER BY ah.observed_at DESC"

    cursor = conn.execute(sql, params)
    return [dict(row) for row in cursor.fetchall()]


def get_new_beers(conn, since_date):
    """Get beers first seen after a date

    Args:
        conn (sqlite3.Connection): Database connection
        since_date (str): ISO format date

    Returns:
        list[dict]: List of new beers
    """
    sql = """
        SELECT
            b.beer_id,
            b.title,
            br.name as vendor,
            b.type,
            b.first_seen_at,
            COUNT(bsl.listing_id) as shop_count
        FROM beers b
        LEFT JOIN breweries br ON b.brewery_id = br.brewery_id
        JOIN beer_shop_listings bsl ON b.beer_id = bsl.beer_id
        WHERE b.first_seen_at >= ?
        GROUP BY b.beer_id
        ORDER BY b.first_seen_at DESC
    """
    cursor = conn.execute(sql, (since_date,))
    return [dict(row) for row in cursor.fetchall()]


def get_newly_available_beers(conn, since_date):
    """Get beers that became available after a date

    Args:
        conn (sqlite3.Connection): Database connection
        since_date (str): ISO format date

    Returns:
        list[dict]: List of newly available beers
    """
    sql = """
        SELECT DISTINCT
            b.beer_id,
            b.title,
            br.name as vendor,
            b.type,
            s.shop_name,
            ah.observed_at as became_available_at
        FROM availability_history ah
        JOIN beer_shop_listings bsl ON ah.listing_id = bsl.listing_id
        JOIN beers b ON bsl.beer_id = b.beer_id
        LEFT JOIN breweries br ON b.brewery_id = br.brewery_id
        JOIN shops s ON bsl.shop_id = s.shop_id
        WHERE ah.available = 1
        AND ah.observed_at >= ?
        ORDER BY ah.observed_at DESC
    """
    cursor = conn.execute(sql, (since_date,))
    return [dict(row) for row in cursor.fetchall()]


def compare_prices_across_shops(conn, beer_id):
    """Compare prices across shops for a beer

    Args:
        conn (sqlite3.Connection): Database connection
        beer_id (int): Beer ID

    Returns:
        list[dict]: List of shops with current prices
    """
    sql = """
        SELECT
            s.shop_name,
            s.shop_url,
            bsl.url as product_url,
            ph.price,
            ph.compare_at_price,
            ah.available
        FROM beer_shop_listings bsl
        JOIN shops s ON bsl.shop_id = s.shop_id
        -- Get latest price
        LEFT JOIN (
            SELECT listing_id, price, compare_at_price
            FROM price_history
            WHERE (listing_id, observed_at) IN (
                SELECT listing_id, MAX(observed_at)
                FROM price_history
                GROUP BY listing_id
            )
        ) ph ON bsl.listing_id = ph.listing_id
        -- Get latest availability
        LEFT JOIN (
            SELECT listing_id, available
            FROM availability_history
            WHERE (listing_id, observed_at) IN (
                SELECT listing_id, MAX(observed_at)
                FROM availability_history
                GROUP BY listing_id
            )
        ) ah ON bsl.listing_id = ah.listing_id
        WHERE bsl.beer_id = ?
        ORDER BY ph.price ASC
    """
    cursor = conn.execute(sql, (beer_id,))
    return [dict(row) for row in cursor.fetchall()]
