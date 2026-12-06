import asyncio
import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

import mymarket_mcp as m

LISTING = {
    "product_id": 1,
    "user_id": 7,
    "username": "Seller",
    "title": "Phone",
    "price": "3999.00",
    "old_price": "0.00",
    "cond_type_id": 2,
    "has_cond_type": True,
    "brand_title": "Apple",
    "model_title": "iPhone",
    "cat_id": 69,
    "category_tree": [{"title": "Phones & Accessories"}, {"title": "Mobile Phones"}],
    "shop": "Phone Shop",
    "order_date": "2026-12-06 11:12:23",
    "views": 5,
    "photos": [{"large": "https://img/1.jpg"}],
}

DETAIL = {
    **{k: v for k, v in LISTING.items() if k != "category_tree"},
    "has_cond_type": None,
    "cond_type_id": 1,
    "descr": "Sealed box",
    "phone": "511 24 ** **",
    "installment_price": 109.82,
    "installment_period": 48,
    "available_to_pick_up": 1,
    "available_to_shipping": 0,
    "attributes": [
        {"AttrTitle": "Storage", "ViewType": 2, "AttrValID": 9, "ValTitles": "256 GB", "AttrValue": None, "DimTitle": None},
        {"AttrTitle": "Year", "ViewType": 2, "AttrValID": 0, "ValTitles": None, "AttrValue": None, "DimTitle": "Y."},
    ],
}

CATEGORIES = {
    "0": [{"cat_id": 6930, "parent_cat_id": 0, "title": "Phones & Accessories", "has_children": 1, "products_count": 9, "has_cond_type": 1}],
    "6930": [
        {"cat_id": 6930, "parent_cat_id": 0, "title": "Phones & Accessories", "has_children": 1, "products_count": 9, "has_cond_type": 1},
        {"cat_id": 69, "parent_cat_id": 6930, "title": "Mobile Phones", "has_children": 0, "products_count": 5, "has_cond_type": 1},
    ],
    "69": [{"cat_id": 69, "parent_cat_id": 6930, "title": "Mobile Phones", "has_children": 0, "products_count": 5, "has_cond_type": 1}],
    "849": [{"cat_id": 849, "parent_cat_id": 160, "title": "Distribution Services", "has_children": 0, "products_count": 3, "has_cond_type": 0}],
}


def ok(data):
    return httpx.Response(200, json={"statusCode": 200, "statusMessage": "Success", "data": data})


def respond(request: httpx.Request, listings: list[dict], detail: dict) -> httpx.Response:
    path = request.url.path.removeprefix("/api/en")
    routes = {
        "/products": lambda: ok({"Prs": listings, "totalCount": len(listings), "pagination": {"currentPage": 1, "totalPages": 1}}),
        "/products/1": lambda: ok({"Product": detail}),
        "/products/404": lambda: httpx.Response(200, json={"statusCode": 404, "statusMessage": "Product not found", "data": []}),
        "/products/403": lambda: httpx.Response(403, text="Just a moment..."),
        "/category": lambda: ok({"categories": CATEGORIES[request.url.params["CatID"]]}),
        "/locations": lambda: httpx.Response(200, json=[{"loc_id": 320, "parent_loc_id": 0, "title": "Tbilisi"}]),
    }
    return routes[path]()


@pytest.fixture
def api(monkeypatch):
    def install(listings=(LISTING,), detail=DETAIL):
        requests = []
        transport = httpx.MockTransport(lambda r: requests.append(r) or respond(r, list(listings), detail))
        monkeypatch.setattr(m, "client", httpx.Client(base_url=m.API, transport=transport))
        return requests

    return install


def test_search_sends_mapped_filters(api):
    requests = api()
    m.search_products(keyword="iphone", category_id=69, price_to=2000, condition="like_new", sort="price_asc", seller_type="shop", page=2, limit=50)
    assert json.loads(requests[0].content) == {
        "Keyword": "iphone",
        "CatID": 69,
        "PriceTo": 2000,
        "CondTypeID": 2,
        "SortID": 3,
        "SellerType": 2,
        "Page": 2,
        "Limit": 50,
    }


def test_search_shapes_listing_with_gel_prices_and_shop_seller(api):
    api()
    listing = m.search_products(keyword="iphone")["products"][0]
    assert {k: listing[k] for k in ("price_gel", "old_price_gel", "condition", "category", "seller", "url")} == {
        "price_gel": 3999.0,
        "old_price_gel": None,
        "condition": "like_new",
        "category": "Mobile Phones",
        "seller": "Phone Shop",
        "url": "https://www.mymarket.ge/en/pr/1/",
    }


def test_search_listing_without_shop_uses_username_and_hides_condition_when_category_has_none(api):
    api(listings=[{**LISTING, "shop": None, "has_cond_type": False}])
    listing = m.search_products()["products"][0]
    assert (listing["seller"], listing["condition"]) == ("Seller", None)


def test_get_product_takes_category_title_and_condition_from_category(api):
    api()
    product = m.get_product(1)
    assert (product["category"], product["condition"]) == ("Mobile Phones", "new")
    assert product["attributes"] == {"Storage": "256 GB"}
    assert product["installment"] == {"monthly_gel": 109.82, "months": 48}
    assert (product["pickup"], product["shipping"], product["seller"]) == (True, False, "Phone Shop")


def test_get_product_in_category_without_condition_has_no_condition(api):
    api(detail={**DETAIL, "cat_id": 849})
    product = m.get_product(1)
    assert (product["category"], product["condition"]) == ("Distribution Services", None)


def test_api_error_inside_http_200_raises(api):
    api()
    with pytest.raises(RuntimeError, match="404: Product not found"):
        m.get_product(404)


def test_cloudflare_block_raises_with_context(api):
    api()
    with pytest.raises(RuntimeError, match=r"GET /products/403 returned HTTP 403 \(blocked by Cloudflare\)"):
        m.get_product(403)


def test_list_categories_excludes_the_parent(api):
    api()
    assert [c["id"] for c in m.list_categories(6930)] == [69]


def test_list_locations_reads_bare_list_response(api):
    api()
    assert m.list_locations() == [{"id": 320, "title": "Tbilisi"}]


@pytest.mark.parametrize("arguments", [{"limit": 0}, {"limit": m.MAX_LIMIT + 1}, {"page": 0}])
def test_search_rejects_out_of_range_paging(api, arguments):
    requests = api()
    with pytest.raises(ToolError, match="validation error"):
        asyncio.run(m.mcp.call_tool("search_products", arguments))
    assert requests == []


def test_attribute_value():
    assert m.attribute_value({"ViewType": 2, "AttrValID": 5, "ValTitles": "48", "AttrValue": None, "DimTitle": "MP"}) == "48 MP"
    assert m.attribute_value({"ViewType": 3, "AttrValID": 1, "ValTitles": "x", "AttrValue": None, "DimTitle": ""}) is True
    assert m.attribute_value({"ViewType": 3, "AttrValID": 0, "ValTitles": "x", "AttrValue": None, "DimTitle": ""}) is False
    assert m.attribute_value({"ViewType": 2, "AttrValID": 0, "ValTitles": None, "AttrValue": None, "DimTitle": "Y."}) is None
