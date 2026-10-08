import re
import copy
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

API = "https://pt.wikipedia.org/w/api.php"
BASE = "https://pt.wikipedia.org"
HEADERS = {
    'User-Agent': 'MediaWiki REST API docs examples/0.1 (https://www.mediawiki.org/wiki/API_talk:REST_API)'
}
PAGE = "Lista de batalhas do Brasil"

# Everything from one of these sections onwards is not a battle list
STOP_SECTIONS = ("referência", "bibliografia", "ver também", "ligações externas", "notas")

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
section = "Introdução"

for el in soup.find_all(["h2", "h3", "li"]):
    # Track the current section (period) and stop at references/bibliography
    if el.name in ("h2", "h3"):
        title = el.get_text(" ", strip=True).replace("[editar]", "").strip()
        if el.name == "h2" and any(k in title.lower() for k in STOP_SECTIONS):
            break
        section = title
        continue

    # Skip footnotes / navigation lists
    if el.find_parent(["ol", "nav"]) or el.find_parent(class_=("references", "reflist", "navbox")):
        continue

    # Work on a copy without nested lists and footnote markers, so a parent item
    # ("Guerra contra Artigas: - Batalha de ...") only contributes its own text/link
    li = copy.copy(el)
    for tag in li.find_all(["ul", "ol", "sup"]):
        tag.decompose()

    text = li.get_text(" ", strip=True)
    name = re.split(r"\s*\(", text, maxsplit=1)[0].strip(" :;*-")
    if not name:
        continue

    url = None
    for link in li.find_all("a", href=True):
        href = link["href"]
        if (
            "redlink=1" in href
            or "new" in link.get("class", [])
            or not href.startswith(("/wiki/", BASE))
            or ":" in href.split("/wiki/")[-1]  # File:, Especial:, etc.
        ):
            continue
        url = urljoin(BASE, href)
        break

    battles.append({"name": name, "url": url, "section": section})

with_page = [b for b in battles if b["url"]]

for b in with_page:
    print(f"{b['name']} -> {b['url']}")

print(f"\n{len(with_page)} battles with an article, {len(battles) - len(with_page)} without")