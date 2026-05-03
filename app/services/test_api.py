

import requests

API_KEY = "AIzaSyBRr0BS-uaGXuU2gwqH5XmUOC9ba0S4V-Q"
CX = "yala-495106"

query = "blue slim fit shirt men"

url = "https://www.googleapis.com/customsearch/v1"

params = {
    "q": query,
    "key": API_KEY,
    "cx": CX,
    "searchType": "image"
}

response = requests.get(url, params=params)

data = response.json()

for item in data.get("items", []):
    print("Title:", item.get("title"))
    print("Image URL:", item.get("link"))
    print("-" * 50)