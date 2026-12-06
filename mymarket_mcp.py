from importlib.metadata import version
from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

API = "https://api.mymarket.ge/api"
SITE = "https://www.mymarket.ge"
USER_AGENT = f"mymarket-mcp/{version('mymarket-mcp')}"
MAX_LIMIT = 100

Lang = Literal["en", "ka", "ru"]
Sort = Literal["newest", "oldest", "price_asc", "price_desc", "most_viewed", "least_viewed", "biggest_discount"]
Condition = Literal["used", "new", "like_new", "for_parts", "outlet"]
SellerType = Literal["private", "shop"]

SORT_IDS = {"newest": 1, "most_viewed": 2, "price_asc": 3, "price_desc": 4, "oldest": 5, "least_viewed": 6, "biggest_discount": 7}
CONDITION_IDS = {"used": 0, "new": 1, "like_new": 2, "for_parts": 3, "outlet": 4}
CONDITION_NAMES = {v: k for k, v in CONDITION_IDS.items()}
SELLER_TYPE_IDS = {"private": 1, "shop": 2}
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
    if response.is_error:
        blocked = " (blocked by Cloudflare)" if response.status_code == 403 else ""
        raise RuntimeError(f"mymarket.ge {method} {path} returned HTTP {response.status_code}{blocked}")
    return unwrap(response.json())


def search_payload(*, keyword, category_id, price_from, price_to, condition, sort, location_id, seller_type, page, limit):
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
        "Limit": limit,
    }
    return {k: v for k, v in payload.items() if v is not None}


def gel(value: str):
    return float(value) or None


def brief(product: dict, lang: str, category: str, has_condition: bool) -> dict:
    return {
        "id": product["product_id"],
        "title": product["title"],
        "price_gel": gel(product["price"]),
        "old_price_gel": gel(product["old_price"]),
        "condition": CONDITION_NAMES.get(product["cond_type_id"]) if has_condition else None,
        "brand": product.get("brand_title"),
        "model": product.get("model_title"),
        "category": category,
        "seller": product.get("shop") or product["username"],
        "seller_id": product["user_id"],
        "posted": product["order_date"],
        "views": product["views"],
        "url": f"{SITE}/{lang}/pr/{product['product_id']}/",
        "photo": product["photos"][0]["large"] if product.get("photos") else None,
    }


def attribute_value(attribute: dict):
    if attribute["ViewType"] == 3:
        return attribute["AttrValID"] == 1
    value = attribute["ValTitles"] or attribute["AttrValue"]
    return None if value is None else " ".join(filter(None, [str(value), attribute["DimTitle"]]))


def categories(parent_id: int, lang: str) -> list[dict]:
    return call("GET", "/category", lang, params={"CatID": parent_id})["categories"]


@mcp.tool(
    description="Search listings on mymarket.ge, Georgia's largest classifieds marketplace. Prices are in GEL. "
    "Get category ids from list_categories and location ids from list_locations.",
    annotations=READ_ONLY,
)
def search_products(
    keyword: str | None = None,
    category_id: int | None = None,
    price_from: Annotated[float | None, Field(description="GEL")] = None,
    price_to: Annotated[float | None, Field(description="GEL")] = None,
    condition: Condition | None = None,
    sort: Sort | None = None,
    location_id: int | None = None,
    seller_type: SellerType | None = None,
    page: Annotated[int, Field(ge=1)] = 1,
    limit: Annotated[int, Field(ge=1, le=MAX_LIMIT)] = 20,
    lang: Lang = "en",
) -> dict:
    data = call(
        "POST",
        "/products",
        lang,
        json=search_payload(
            keyword=keyword,
            category_id=category_id,
            price_from=price_from,
            price_to=price_to,
            condition=condition,
            sort=sort,
            location_id=location_id,
            seller_type=seller_type,
            page=page,
            limit=limit,
        ),
    )
    return {
        "total": data["totalCount"],
        "page": data["pagination"]["currentPage"],
        "total_pages": data["pagination"]["totalPages"],
        "products": [brief(p, lang, p["category_tree"][-1]["title"], p["has_cond_type"]) for p in data["Prs"]],
    }


@mcp.tool(
    description="Full details of one mymarket.ge listing: description, attributes, all photos, delivery and installment options.",
    annotations=READ_ONLY,
)
def get_product(product_id: int, lang: Lang = "en") -> dict:
    product = call("GET", f"/products/{product_id}", lang)["Product"]
    category = next(c for c in categories(product["cat_id"], lang) if c["cat_id"] == product["cat_id"])
    attributes = {a["AttrTitle"]: attribute_value(a) for a in product.get("attributes") or []}
    return {
        **brief(product, lang, category["title"], bool(category["has_cond_type"])),
        "description": product.get("descr"),
        "attributes": {k: v for k, v in attributes.items() if v is not None},
        "photos": [p["large"] for p in product.get("photos") or []],
        "quantity": product.get("quantity"),
        "phone_masked": product.get("phone"),
        "seller_listings": product.get("user_products_count"),
        "rating": product.get("rating"),
        "pickup": bool(product.get("available_to_pick_up")),
        "shipping": bool(product.get("available_to_shipping")),
        "installment": {"monthly_gel": product["installment_price"], "months": product["installment_period"]}
        if product.get("installment_price")
        else None,
    }


@mcp.tool(
    description="mymarket.ge categories under parent_id (0 = top level), with listing counts. Drill down with a child's id.",
    annotations=READ_ONLY,
)
def list_categories(parent_id: int = 0, lang: Lang = "en") -> list[dict]:
    return [
        {
            "id": c["cat_id"],
            "title": c["title"],
            "parent_id": c["parent_cat_id"],
            "has_children": bool(c["has_children"]),
            "products": c["products_count"],
        }
        for c in categories(parent_id, lang)
        if c["cat_id"] != parent_id
    ]


@mcp.tool(description="mymarket.ge cities and regions, for search_products location_id.", annotations=READ_ONLY)
def list_locations(lang: Lang = "en") -> list[dict]:
    return [{"id": loc["loc_id"], "title": loc["title"]} for loc in call("GET", "/locations", lang, params={"OnlyParents": 1})]


def main():
    mcp.run()


if __name__ == "__main__":
    main()
