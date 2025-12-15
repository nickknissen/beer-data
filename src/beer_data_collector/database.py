import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from pathlib import Path

DB_SCHEMA = """
-- Breweries/Vendors table (canonical names)
CREATE TABLE IF NOT EXISTS breweries (
    brewery_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    normalized_name TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_breweries_normalized ON breweries(normalized_name);

-- Brewery aliases for name variations
CREATE TABLE IF NOT EXISTS brewery_aliases (
    alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brewery_id INTEGER NOT NULL,
    alias TEXT NOT NULL UNIQUE,
    normalized_alias TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (brewery_id) REFERENCES breweries(brewery_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_brewery_aliases_normalized ON brewery_aliases(normalized_alias);

-- Core entity: unique beers (brewery + title)
CREATE TABLE IF NOT EXISTS beers (
    beer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    brewery_id INTEGER,
    type TEXT,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (brewery_id) REFERENCES breweries(brewery_id) ON DELETE SET NULL,
    UNIQUE(brewery_id, title)
);
CREATE INDEX IF NOT EXISTS idx_beers_brewery ON beers(brewery_id);
CREATE INDEX IF NOT EXISTS idx_beers_type ON beers(type);
CREATE INDEX IF NOT EXISTS idx_beers_title ON beers(title);

-- Shops table
CREATE TABLE IF NOT EXISTS shops (
    shop_id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_name TEXT NOT NULL UNIQUE,
    shop_url TEXT NOT NULL,
    platform TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Shop-specific beer listings (tracks which shops sell which beers)
CREATE TABLE IF NOT EXISTS beer_shop_listings (
    listing_id INTEGER PRIMARY KEY AUTOINCREMENT,
    beer_id INTEGER NOT NULL,
    shop_id INTEGER NOT NULL,
    shop_product_id TEXT NOT NULL,
    url TEXT NOT NULL,
    first_listed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (beer_id) REFERENCES beers(beer_id) ON DELETE CASCADE,
    FOREIGN KEY (shop_id) REFERENCES shops(shop_id) ON DELETE CASCADE,
    UNIQUE(shop_id, shop_product_id)
);
CREATE INDEX IF NOT EXISTS idx_listings_beer ON beer_shop_listings(beer_id);
CREATE INDEX IF NOT EXISTS idx_listings_shop ON beer_shop_listings(shop_id);

-- Historical price tracking (insert on change)
CREATE TABLE IF NOT EXISTS price_history (
    price_id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL,
    price REAL NOT NULL,
    compare_at_price REAL,
    observed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (listing_id) REFERENCES beer_shop_listings(listing_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_price_listing ON price_history(listing_id);
CREATE INDEX IF NOT EXISTS idx_price_observed ON price_history(observed_at);

-- Historical availability tracking (insert on change)
CREATE TABLE IF NOT EXISTS availability_history (
    availability_id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL,
    available BOOLEAN NOT NULL,
    observed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (listing_id) REFERENCES beer_shop_listings(listing_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_availability_listing ON availability_history(listing_id);
CREATE INDEX IF NOT EXISTS idx_availability_observed ON availability_history(observed_at);

-- Scrape runs tracking (audit log)
CREATE TABLE IF NOT EXISTS scrape_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    status TEXT NOT NULL,
    shops_scraped INTEGER DEFAULT 0,
    beers_processed INTEGER DEFAULT 0,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_scrape_runs_started ON scrape_runs(started_at);
"""


def normalize_brewery_name(name):
    """Normalize brewery name for matching

    Args:
        name (str): Brewery name

    Returns:
        str: Normalized name (lowercase, no special chars, no whitespace)
    """
    if not name:
        return ""

    # Normalize unicode characters (é -> e, ø -> o, etc.)
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ASCII", "ignore").decode("ASCII")

    # Lowercase and remove special characters
    name = name.lower()
    name = re.sub(r"[^a-z0-9\s]", "", name)
    return re.sub(r"\s+", "", name)


def get_db_path():
    """Get the path to the SQLite database file"""
    return str(Path.cwd() / "beers.db")


def init_database(db_path):
    """Initialize database with schema

    Args:
        db_path (str): Path to SQLite database file
    """
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(DB_SCHEMA)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_db_connection(db_path):
    """Context manager for database connections

    Args:
        db_path (str): Path to SQLite database file

    Yields:
        sqlite3.Connection: Database connection with row_factory set to Row

    Example:
        with get_db_connection(get_db_path()) as conn:
            cursor = conn.execute("SELECT * FROM beers")
            for row in cursor:
                print(row['title'])
    """
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row  # Enable dict-like access
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise RuntimeError(f"Database operation failed: {e}") from e
        finally:
            conn.close()
    except sqlite3.Error as e:
        raise RuntimeError(f"Database connection failed: {e}") from e
