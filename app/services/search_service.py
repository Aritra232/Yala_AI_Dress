import os
import requests
from dotenv import load_dotenv
import re

load_dotenv()

API_KEY = os.getenv("GOOGLE_SEARCH_API_KEY")
CX = os.getenv("GOOGLE_CX")


def extract_price(text):
    match = re.search(r"\$\d+|\d+\s?USD|\d+\s?BDT", text)
    return match.group() if match else "N/A"


def search_product(query):
    url = "https://www.googleapis.com/customsearch/v1"

    params = {
        "q": query,
        "key": API_KEY,
        "cx": CX
    }

    response = requests.get(url, params=params)
    data = response.json()

    items = data.get("items", [])
    if not items:
        return None

    item = items[0]

    images = item.get("pagemap", {}).get("cse_image", [])
    image_url = images[0].get("src") if images else None

    return {
        "name": item.get("title"),
        "link": item.get("link"),
        "image": image_url,
        "price": extract_price(item.get("snippet", ""))
    }


def get_product_recommendations(outfit_json, gender):
    results = {}

    for key, value in outfit_json.items():
        query = f"{value} {gender} buy price"

        product = search_product(query)

        results[key] = product if product else {
            "name": value,
            "price": "N/A",
            "image": None,
            "link": None
        }

    return results