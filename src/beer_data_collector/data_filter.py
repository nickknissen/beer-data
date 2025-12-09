def is_taste_box_or_gift_card(product):
    """Check if product is a taste box or gift card"""
    # Check title
    title_lower = product["title"].lower()
    title_keywords = [
        # Gift-related terms
        "gave",
        "gift",
        "gaveæske",
        "gavekort",
        # Box and set terms
        "kasse",
        "box",
        "sæt",
        "set",
        "bundle",
        "collection",
        # Tasting and mix terms
        "smag",
        "taste",
        "mix",
        "udgave",
        # Multi-pack indicators
        "pakke",
        "pack",
        "stk",
        # Accessories
        "glas",
        "glass",
        "krus",
        # Common prefixes/suffixes
        " m.",
        " fra",
        " til",
        " med",
    ]

    # Check product type and tags
    product_type = product.get("product_type", "").lower()
    type_keywords = [
        "gift",
        "gave",
        "box",
        "set",
        "sæt",
        "pack",
        "pakke",
        "collection",
        "bundle",
        "mix",
        "multi",
        "glas",
        "glass",
    ]

    # Check tags
    tags = [tag.lower() for tag in product.get("tags", [])]
    tag_keywords = [
        "gift",
        "gave",
        "box",
        "set",
        "sæt",
        "pack",
        "pakke",
        "collection",
        "bundle",
        "mix",
        "multi",
        "glas",
        "glass",
    ]

    # Check vendor
    vendor_lower = product.get("vendor", "").lower()
    vendor_keywords = ["gift", "gave", "glas", "glass"]

    # Check for quantity indicators in title
    has_quantity = any(
        qty in title_lower
        for qty in [
            "3x",
            "4x",
            "6x",
            "12x",
            "24x",
            "3 x",
            "4 x",
            "6 x",
            "12 x",
            "24 x",
            "3 stk",
            "4 stk",
            "6 stk",
            "12 stk",
            "24 stk",
            "3-pack",
            "4-pack",
            "6-pack",
            "12-pack",
            "24-pack",
        ]
    )

    return (
        any(keyword in title_lower for keyword in title_keywords)
        or any(keyword in product_type for keyword in type_keywords)
        or any(keyword in tag for tag in tags for keyword in tag_keywords)
        or any(keyword in vendor_lower for keyword in vendor_keywords)
        or has_quantity
    )
