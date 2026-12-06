from typing import Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

API = "https://api.mymarket.ge/api"
SITE = "https://www.mymarket.ge"
USER_AGENT = "mymarket-mcp/0.1"

Lang = Literal["en", "ka", "ru"]
Sort = Literal["newest", "oldest", "price_asc", "price_desc", "most_viewed", "least_viewed", "biggest_discount"]
Condition = Literal["used", "new", "like_new", "for_parts", "outlet"]
SellerType = Literal["private", "shop"]

SORT_IDS = {"newest": 1, "most_viewed": 2, "price_asc": 3, "price_desc": 4, "oldest": 5, "least_viewed": 6, "biggest_discount": 7}
CONDITION_IDS = {"used": 0, "new": 1, "like_new": 2, "for_parts": 3, "outlet": 4}
CONDITION_NAMES = {v: k for k, v in CONDITION_IDS.items()}
SELLER_TYPE_IDS = {"private": 1, "shop": 2}
CURRENCIES = {1: "USD", 3: "GEL"}
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)

mcp = MCPServer("mymarket")
client = httpx.Client(base_url=API, headers={"User-Agent": USER_AGENT}, timeout=30)


def unwrap(body):
    if isinstance(body, list):
        return body
    if body.get("statusCode") != 200:
        raise RuntimeError(f"mymarket.ge API error {body.get('statusCode')}: {body.get('statusMessage')}")
    return body["data"]


def call(method: str, path: str, lang: str, **kwargs):
    response = client.request(method, f"/{lang}{path}", **kwargs)
    response.raise_for_status()
    return unwrap(response.json())


def search_payload(keyword, category_id, price_from, price_to, condition, sort, location_id, seller_type, page, limit):
    payload = {
        "Keyword": keyword,
        "CatID": category_id,
        "PriceFrom": price_from,
        "PriceTo": price_to,
        "CondTypeID": CONDITION_IDS.get(condition),
        "SortID": SORT_IDS.get(sort),
        "LocID": location_id,
        "SellerType": SELLER_TYPE_IDS.get(seller_type),
        "Page": page,
        "Limit": min(limit, 100),
    }
    return {k: v for k, v in payload.items() if v is not None}


def price(value):
    return float(value) or None


def seller(product: dict):
    shop = product.get("shop")
    return shop.get("title", product["username"]) if isinstance(shop, dict) else product["username"]


def brief(product: dict, lang: str) -> dict:
    tree = product.get("category_tree") or []
    return {
        "id": product["product_id"],
        "title": product["title"],
        "price": price(product["price"]),
        "old_price": price(product["old_price"]),
        "currency": CURRENCIES.get(product["currency_id"], product["currency_id"]),
        "condition": CONDITION_NAMES.get(product["cond_type_id"]) if product.get("has_cond_type") is not False else None,
        "brand": product.get("brand_title"),
        "model": product.get("model_title"),
        "category": tree[-1]["title"] if tree else product["cat_id"],
        "seller": seller(product),
        "seller_id": product["user_id"],
        "posted": product["order_date"],
        "views": product["views"],
        "url": f"{SITE}/{lang}/pr/{product['product_id']}/",
        "photo": product["photos"][0]["large"] if product.get("photos") else None,
    }


def attribute_value(attribute: dict):
    value = attribute["ValTitles"] or attribute["AttrValue"]
    return (
        attribute["AttrValID"] == 1
        if attribute["ViewType"] == 3
        else " ".join(filter(None, [str(value), attribute["DimTitle"]])) if value is not None else None
    )


@mcp.tool(
    description="Search listings on mymarket.ge, Georgia's largest classifieds marketplace. Prices are mostly in GEL. "
    "Get category ids from list_categories and location ids from list_locations. limit is at most 100.",
    annotations=READ_ONLY,
)
def search_products(
    keyword: str | None = None,
    category_id: int | None = None,
    price_from: float | None = None,
    price_to: float | None = None,
    condition: Condition | None = None,
    sort: Sort | None = None,
    location_id: int | None = None,
    seller_type: SellerType | None = None,
    page: int = 1,
    limit: int = 20,
    lang: Lang = "en",
) -> dict:
    data = call(
        "POST",
        "/products",
        lang,
        json=search_payload(keyword, category_id, price_from, price_to, condition, sort, location_id, seller_type, page, limit),
    )
    return {
        "total": data["totalCount"],
        "page": data["pagination"]["currentPage"],
        "total_pages": data["pagination"]["totalPages"],
        "products": [brief(p, lang) for p in data["Prs"]],
    }


@mcp.tool(
    description="Full details of one mymarket.ge listing: description, attributes, all photos, delivery and installment options.",
    annotations=READ_ONLY,
)
def get_product(product_id: int, lang: Lang = "en") -> dict:
    product = call("GET", f"/products/{product_id}", lang)["Product"]
    attributes = {a["AttrTitle"]: attribute_value(a) for a in product.get("attributes") or []}
    return {
        **brief(product, lang),
        "description": product.get("descr"),
        "attributes": {k: v for k, v in attributes.items() if v is not None},
        "photos": [p["large"] for p in product.get("photos") or []],
        "quantity": product.get("quantity"),
        "phone_masked": product.get("phone"),
        "seller_listings": product.get("user_products_count"),
        "rating": product.get("rating"),
        "pickup": bool(product.get("available_to_pick_up")),
        "shipping": bool(product.get("available_to_shipping")),
        "installment": {"monthly": product["installment_price"], "months": product["installment_period"]}
        if product.get("installment_price")
        else None,
    }


@mcp.tool(description="mymarket.ge categories under parent_id (0 = top level), with listing counts. Drill down with a child's id.", annotations=READ_ONLY)
def list_categories(parent_id: int = 0, lang: Lang = "en") -> list[dict]:
    return [
        {
            "id": c["cat_id"],
            "title": c["title"],
            "parent_id": c["parent_cat_id"],
            "has_children": bool(c["has_children"]),
            "products": c["products_count"],
        }
        for c in call("GET", "/category", lang, params={"CatID": parent_id})["categories"]
        if c["cat_id"] != parent_id
    ]


@mcp.tool(description="mymarket.ge cities and regions, for search_products location_id.", annotations=READ_ONLY)
def list_locations(lang: Lang = "en") -> list[dict]:
    return [{"id": l["loc_id"], "title": l["title"]} for l in call("GET", "/locations", lang, params={"OnlyParents": 1})]


def main():
    mcp.run()


if __name__ == "__main__":
    main()
