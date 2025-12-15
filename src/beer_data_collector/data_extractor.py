import html
import re

# Title parsing constants
SPLIT_PARTS_TWO = 2
SPLIT_PARTS_THREE = 3


def extract_vendor_from_title(title, shop):
    """Extract vendor from title based on shop-specific rules"""
    if shop == "A good case":
        parts = title.split(" - ", 1)
        if len(parts) == SPLIT_PARTS_TWO:
            return parts[0], parts[1]
    elif shop == "Beermatch":
        # Beermatch format: "Brewery - Beer Name"
        parts = title.split(" - ", 1)
        if len(parts) == SPLIT_PARTS_TWO:
            return parts[0].strip(), parts[1].strip()
    elif shop in ("Billig Specialøl", "Ølbiksen", "The beer hive", "ØL2GO"):
        title = html.unescape(title)
        # Handle HTML encoded dash (&#8211;), en dash, and regular dash (-)
        parts = title.split("-", 1)
        if len(parts) == SPLIT_PARTS_TWO:
            vendor = parts[0].strip()
            title = parts[1].strip()
            return vendor, title

    return None, title


def extract_beer_type(product, tags=None):  # noqa: PLR0911, PLR0912
    """Extract beer type from product data using shop-specific rules

    Args:
        product (dict): Product data containing at least 'shop', 'title', and
            optionally 'product_type'
        tags (list, optional): List of product tags that might contain beer
            type information

    Returns:
        str: Extracted beer type or empty string if not found
    """
    if not tags:
        tags = []

    shop = product["shop"]
    title = product["title"]
    product_type = product.get("product_type", "")

    # First try to get type from product_type field if it's meaningful
    if product_type and product_type.lower() != "uncategorized":
        return product_type.strip()

    # Shop-specific rules for extracting type from title
    if shop == "A good case":
        # Type is after the last dash
        parts = title.split(" - ")
        if len(parts) >= SPLIT_PARTS_TWO:
            return parts[-1].strip()
    elif shop == "Hos Rune":
        # First check product_type field
        if product_type and product_type.strip() != "":
            return product_type.strip()
    elif shop == "Beer shoppen":
        # Try parentheses format first: "Beer Name (Type / ABV% / Size)"
        match = re.search(r"\((.*?)\)", title)
        if match:
            parts = match.group(1).split("/")
            if parts:
                return parts[0].strip()

        # Try parentheses format with regex pattern
        match = re.search(r"\((.*?)(?:/|\s*,\s*)\s*\d+(?:[,.]\d+)?%", title)
        if match:
            return match.group(1).strip()

        # Try dash format: "Beer Name - Size, ABV%, Type"
        parts = title.split(" - ")
        if len(parts) > 1:
            subparts = parts[-1].split(",")
            if len(subparts) > SPLIT_PARTS_TWO:
                return subparts[-1].strip()

        # Try alternate dash format
        match = re.search(
            r"-\s*(?:\d+\s*cl\s*,\s*)?(?:\d+(?:[,.]\d+)?%\s*,\s*)?(.*?)(?:\s*-|\s*$)", title
        )
        if match:
            return match.group(1).strip()
    elif shop in ["Billig Specialøl", "ØL2GO"]:
        # Try to extract from Øltype attribute in WooCommerce data
        return product_type.strip() if product_type else ""

    # Fallback: Look for common beer types in the title
    common_types = [
        "IPA",
        "DIPA",
        "TIPA",
        "NEIPA",
        "Stout",
        "Porter",
        "Lager",
        "Pilsner",
        "Ale",
        "Sour",
        "Gose",
        "Berliner",
        "Barleywine",
        "Quadrupel",
        "Tripel",
        "Dubbel",
        "Pale Ale",
        "Saison",
    ]

    title_lower = title.lower()
    for beer_type in common_types:
        if beer_type.lower() in title_lower:
            return beer_type

    return ""
