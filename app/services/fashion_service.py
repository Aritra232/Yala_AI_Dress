import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("RAPIDAPI_KEY")


# ---------------- ASOS SEARCH ---------------- #
def search_asos(query):
    url = "https://asos2.p.rapidapi.com/products/v2/list"

    params = {
        "q": query,
        "store": "US",
        "offset": "0",
        "limit": "1",
        "country": "US",
        "sort": "freshness",
        "currency": "USD",
        "sizeSchema": "US",
        "lang": "en-US"
    }

    headers = {
        "X-RapidAPI-Key": API_KEY,
        "X-RapidAPI-Host": "asos2.p.rapidapi.com"
    }

    try:
        res = requests.get(url, headers=headers, params=params)
        data = res.json()

        products = data.get("products", [])
        if not products:
            return None

        item = products[0]

        return {
            "name": item.get("name"),
            "price": item.get("price", {}).get("current", {}).get("text"),
            "image": f"https://{item.get('imageUrl')}" if item.get("imageUrl") else None,
            "link": f"https://www.asos.com/{item.get('url')}" if item.get("url") else None
        }

    except Exception as e:
        print("ASOS ERROR:", e)
        return None


# ---------------- FARFETCH (LIMITED) ---------------- #
def search_farfetch(query):
    url = "https://farfetch3.p.rapidapi.com/search"

    headers = {
        "X-RapidAPI-Key": API_KEY,
        "X-RapidAPI-Host": "farfetch3.p.rapidapi.com"
    }

    params = {
        "query": query
    }

    try:
        res = requests.get(url, headers=headers, params=params)
        data = res.json()

        items = data.get("items", [])
        if not items:
            return None

        item = items[0]

        return {
            "name": item.get("name"),
            "price": item.get("price"),
            "image": item.get("image"),
            "link": item.get("url")
        }

    except Exception as e:
        print("FARFETCH ERROR:", e)
        return None


# Helper function to extract category and create fallback search
def get_category_fallback(item_description, category_key):
    """
    Extract base category and create similar product search
    e.g., 'navy denim jeans' -> search for 'jeans' (not shirts)
    """
    item_lower = item_description.lower()
    
    # Category mappings for fallback
    category_map = {
        "upper_wear": ["shirt", "top", "blouse", "tee", "sweater", "jacket", "blazer"],
        "lower_wear": ["pants", "jeans", "trousers", "shorts", "skirt"],
        "footwear": ["shoes", "boots", "sneakers", "heels", "sandals"],
        "accessories": ["watch", "belt", "bag", "hat", "scarf"]
    }
    
    # Find matching words in description
    for word in category_map.get(category_key, []):
        if word in item_lower:
            return word  # Found the category
    
    return None


# ASOS search with smart category fallback
def search_asos_with_fallback(query, category_key):
    """Search ASOS with primary query, fallback to category-based search"""
    # Try primary search
    product = search_asos(query)
    if product:
        return product
    
    # Try category fallback (similar product, not opposite)
    category = get_category_fallback(query, category_key)
    if category:
        fallback_query = f"{category}"
        print(f"Primary search failed. Trying category fallback: {fallback_query}")
        product = search_asos(fallback_query)
        if product:
            return product
    
    return None


# ---------------- MAIN FUNCTION WITH SMART FALLBACK ---------------- #
def get_fashion_products(outfit_json, gender):
    results = {}

    for key, value in outfit_json.items():
        query = f"{value} {gender}"

        # 1️⃣ Try ASOS with smart fallback
        product = search_asos_with_fallback(query, key)

        # 2️⃣ If still not found, try Farfetch
        if not product:
            product = search_farfetch(query)
        
        # 3️⃣ Farfetch category fallback
        if not product:
            category = get_category_fallback(value, key)
            if category:
                print(f"Trying Farfetch category fallback: {category}")
                product = search_farfetch(category)

        # 4️⃣ Final fallback - show the user description
        if not product:
            product = {
                "name": value,
                "price": "N/A",
                "image": None,
                "link": None
            }

        results[key] = product

    return results