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


# ---------------- MAIN FUNCTION ---------------- #
def get_fashion_products(outfit_json, gender):
    results = {}

    for key, value in outfit_json.items():
        query = f"{value} {gender}"

        # 1️⃣ Try ASOS
        product = search_asos(query)

        # 2️⃣ Fallback → Farfetch
        if not product:
            product = search_farfetch(query)

        # 3️⃣ Final fallback
        if not product:
            product = {
                "name": value,
                "price": "N/A",
                "image": None,
                "link": None
            }

        results[key] = product

    return results