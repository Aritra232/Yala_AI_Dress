import os
import uuid
import requests
from dotenv import load_dotenv
from typing import Any, Dict, List
import re

load_dotenv()

API_KEY = os.getenv("RAPIDAPI_KEY")


# ---------------- ASOS SEARCH ---------------- #
def search_asos(query, limit=3):
    url = "https://asos2.p.rapidapi.com/products/v2/list"

    params = {
        "q": query,
        "store": "US",
        "offset": "0",
        "limit": str(max(limit, 5)),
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
        res = requests.get(url, headers=headers, params=params, timeout=10)
        data = res.json()

        products = data.get("products", [])
        if not products:
            return []

        results = []

        for item in products[:limit]:
            results.append({
                "name": item.get("name"),
                "price": item.get("price", {}).get("current", {}).get("text"),
                "image": f"https://{item.get('imageUrl')}" if item.get("imageUrl") else None,
                "link": f"https://www.asos.com/{item.get('url')}" if item.get("url") else None,
                "source": "asos"
            })

        return results

    except Exception as e:
        print("ASOS ERROR:", e)
        return []


# ---------------- FARFETCH (LIMITED) ---------------- #
def search_farfetch(query, limit=3):
    url = "https://farfetch3.p.rapidapi.com/search"

    headers = {
        "X-RapidAPI-Key": API_KEY,
        "X-RapidAPI-Host": "farfetch3.p.rapidapi.com"
    }

    params = {
        "query": query
    }

    try:
        res = requests.get(url, headers=headers, params=params, timeout=10)
        data = res.json()

        items = data.get("items", [])
        if not items:
            return []

        results = []

        for item in items[:limit]:
            results.append({
                "name": item.get("name"),
                "price": item.get("price"),
                "image": item.get("image"),
                "link": item.get("url"),
                "source": "farfetch"
            })

        return results

    except Exception as e:
        print("FARFETCH ERROR:", e)
        return []


def _normalize_queries(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    return [str(value).strip()] if str(value).strip() else []


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z]+", (text or "").lower())


def _score_product_match(query: str, product_name: str) -> int:
    query_tokens = set(_tokenize(query))
    name_tokens = set(_tokenize(product_name))

    if not query_tokens or not name_tokens:
        return 0

    overlap = len(query_tokens.intersection(name_tokens))
    score = overlap

    # Penalize obvious category mismatches.
    if "loafer" in query_tokens and "bag" in name_tokens:
        score -= 4
    if "boot" in query_tokens and "sandal" in name_tokens:
        score -= 3
    if "belt" in query_tokens and "bag" in name_tokens:
        score -= 4
    if "watch" in query_tokens and "watch" not in name_tokens:
        score -= 2

    return score


def _collect_candidates(query: str, gender: str, limit: int = 3) -> List[Dict[str, Any]]:
    search_query = f"{query} {gender}".strip()
    candidates = []

    for candidate in search_asos(search_query, limit=limit):
        candidates.append(candidate)

    for candidate in search_farfetch(search_query, limit=limit):
        if not any(existing.get("name") == candidate.get("name") for existing in candidates):
            candidates.append(candidate)

    scored = []
    for candidate in candidates:
        score = _score_product_match(query, candidate.get("name", ""))
        scored.append((score, candidate))

    scored.sort(key=lambda item: item[0], reverse=True)
    filtered = [candidate for score, candidate in scored if score > 0]

    return (filtered or candidates)[:limit]


def get_fashion_products(outfit_plan, gender, max_queries_per_category=1, max_products_per_query=1):
    response = {
        "base_garments": [],
        "required_accessories": [],
        "shoes": []
    }

    shopping_queries = outfit_plan.get("shopping_queries", {}) if isinstance(outfit_plan, dict) else {}

    category_map = {
        "base_garments": _normalize_queries(shopping_queries.get("base_garments")) or _normalize_queries(outfit_plan.get("base_garments") if isinstance(outfit_plan, dict) else []),
        "required_accessories": _normalize_queries(shopping_queries.get("required_accessories")) or _normalize_queries(outfit_plan.get("required_accessories") if isinstance(outfit_plan, dict) else []) or _normalize_queries(outfit_plan.get("missing_items") if isinstance(outfit_plan, dict) else []),
        "shoes": _normalize_queries(shopping_queries.get("shoes")) or _normalize_queries(outfit_plan.get("shoe_style") if isinstance(outfit_plan, dict) else [])
    }

    for category, queries in category_map.items():
        for query in queries[:max_queries_per_category]:
            candidates = _collect_candidates(query, gender, limit=max_products_per_query)
            primary_product = candidates[0] if candidates else None
            similar_products = []

            response[category].append({
                "query": query,
                "primary_product": primary_product,
                "similar_products": similar_products
            })

    return response


def get_grounded_products(products_by_category, max_per_category=1):
    grounded_products = []

    if not isinstance(products_by_category, dict):
        return grounded_products

    for category, entries in products_by_category.items():
        taken = 0
        if not isinstance(entries, list):
            continue

        for entry in entries:
            if taken >= max_per_category:
                break

            chosen = entry.get("primary_product")
            if not chosen:
                similar = entry.get("similar_products", [])
                chosen = similar[0] if similar else None

            if not chosen or not chosen.get("image"):
                continue

            product_copy = dict(chosen)
            product_copy["category"] = category
            product_copy["query"] = entry.get("query")

            grounded_products.append(product_copy)
            taken += 1

    return grounded_products


def get_single_best_product(products_by_category):
    for category in ["shoes", "required_accessories", "base_garments"]:
        entries = products_by_category.get(category, []) if isinstance(products_by_category, dict) else []
        for entry in entries:
            primary = entry.get("primary_product")
            if primary:
                chosen = dict(primary)
                chosen["category"] = category
                chosen["query"] = entry.get("query")
                return chosen
    return None


def download_product_reference_images(grounded_products, output_dir, max_images=4):
    os.makedirs(output_dir, exist_ok=True)
    saved_paths = []

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Referer": "https://www.asos.com/"
    }

    for product in grounded_products[:max_images]:
        image_url = product.get("image")
        if not image_url:
            continue

        try:
            response = requests.get(image_url, headers=headers, timeout=20, allow_redirects=True)
            if response.status_code != 200:
                continue

            ext = ".jpg"
            content_type = response.headers.get("Content-Type", "")
            if "png" in content_type.lower():
                ext = ".png"
            elif "webp" in content_type.lower():
                ext = ".webp"

            filename = f"ref_{uuid.uuid4().hex}{ext}"
            file_path = os.path.join(output_dir, filename)

            with open(file_path, "wb") as img_file:
                img_file.write(response.content)

            saved_paths.append(file_path)
        except Exception as error:
            print("REFERENCE IMAGE DOWNLOAD ERROR:", error)

    return saved_paths