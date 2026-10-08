import requests
from bs4 import BeautifulSoup

API = "https://pt.wikipedia.org/w/api.php"
HEADERS = {
    'User-Agent': 'MediaWiki REST API docs examples/0.1 (https://www.mediawiki.org/wiki/API_talk:REST_API)'
}
PAGE = "Lista de batalhas de Portugal"

# A header counts as the "battle" column if it contains one of these words...
NAME_KEYWORDS = ("conflito", "batalha", "nome", "combate", "cerco", "evento")
# ...unless it also contains one of these (e.g. "Resultado da batalha", "Data da batalha")
EXCLUDE_KEYWORDS = ("data", "local", "resultado", "observ", "v/d", "vencedor", "notas")


def find_name_column(headers):
    for i, h in enumerate(headers):
        h = h.lower()
        if any(k in h for k in EXCLUDE_KEYWORDS):
            continue
        if any(k in h for k in NAME_KEYWORDS):
            return i
    return None


params = {
    "action": "parse",
    "page": PAGE,
    "prop": "text",
    "format": "json",
    "formatversion": 2,
    "redirects": 1,
}
html = requests.get(API, headers=HEADERS, params=params).json()["parse"]["text"]
soup = BeautifulSoup(html, "html.parser")

battles = []
for n, table in enumerate(soup.select("table.wikitable"), start=1):
    headers = [th.get_text(" ", strip=True) for th in table.find("tr").find_all("th")]
    col = find_name_column(headers)

    if col is None:
        print(f"[!] Table {n} skipped, no battle column found. Headers: {headers}")
        continue

    for row in table.find_all("tr")[1:]:
        cells = row.find_all(["td", "th"])
        if len(cells) <= col:
            continue
        cell = cells[col]
        name = cell.get_text(" ", strip=True)

        link = cell.find("a", href=True)
        url = None
        if link and "redlink=1" not in link["href"] and "new" not in link.get("class", []):
            url = "https://pt.wikipedia.org" + link["href"]

        battles.append({"name": name, "url": url, "table": n, "column": headers[col]})

with_page = [b for b in battles if b["url"]]

for b in with_page:
    print(f"{b['name']} -> {b['url']}")

print(f"\n{len(with_page)} battles with an article, {len(battles) - len(with_page)} without")