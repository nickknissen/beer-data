import html
import re


def extract_vendor_from_title(title, shop):
    """Extract vendor from title based on shop-specific rules"""
    if shop == "A good case":
        parts = title.split(" - ", 1)
        if len(parts) == 2:
            return parts[0], parts[1]
    elif shop == "Billig Specialøl" or shop == "Ølbiksen" or shop == "The beer hive" or shop == "ØL2GO":
        title = html.unescape(title)
        # Handle HTML encoded dash (&#8211;), en dash (–), and regular dash (-)
        parts = title.split("–", 1)
        if len(parts) == 2:
            vendor = parts[0].strip()
            title = parts[1].strip()
            return vendor, title
    
    return None, title

def extract_beer_type(product):
    """Extract beer type based on shop-specific rules"""
    shop = product["shop"]
    title = product["title"]
    
    if shop == "A good case":
        # Type is after the last dash
        parts = title.split(" - ")
        if len(parts) >= 2:
            return parts[-1].strip()
    elif shop == "Hos Rune":
        # Type is in product_type
        return product.get("product_type", "").strip()
    elif shop == "Beer shoppen":
        # Type is in parentheses or after dash, followed by alcohol percentage
        # Examples:
        # "Big Doink (Double IPA / 8,0% / 44cl)"
        # "CHUR - 44cl, 7%, NZ IPA"
        # "Freak Wave Gamma Neipa - 44 cl- 6,5%"
        
        # Try parentheses format first
        match = re.search(r'\((.*?)(?:/|\s*,\s*)\s*\d+(?:[,.]\d+)?%', title)
        if match:
            return match.group(1).strip()
            
        # Try dash format
        match = re.search(r'-\s*(?:\d+\s*cl\s*,\s*)?(?:\d+(?:[,.]\d+)?%\s*,\s*)?(.*?)(?:\s*-|\s*$)', title)
        if match:
            return match.group(1).strip()
            
        # Try looking for common beer types
        beer_types = ["IPA", "NEIPA", "Lager", "Stout", "Porter", "Pale Ale", "Sour", "Saison"]
        for beer_type in beer_types:
            if beer_type.lower() in title.lower():
                return beer_type
    
    return "N/A"