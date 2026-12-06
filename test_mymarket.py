from mymarket_mcp import attribute_value, brief, search_payload

ITEM = {
    "product_id": 1,
    "user_id": 7,
    "username": "Seller",
    "title": "Phone",
    "price": "3999.00",
    "old_price": "0.00",
    "currency_id": 3,
    "cond_type_id": 2,
    "has_cond_type": True,
    "brand_title": "Apple",
    "model_title": "iPhone",
    "cat_id": 69,
    "category_tree": [{"title": "Phones & Accessories"}, {"title": "Mobile Phones"}],
    "shop": None,
    "order_date": "2026-12-06 11:12:23",
    "views": 5,
    "photos": [{"large": "https://img/1.jpg"}],
}


def test_search_payload_maps_names_and_drops_unset():
    assert search_payload("iphone", 69, None, 2000, "like_new", "price_asc", None, "shop", 2, 500) == {
        "Keyword": "iphone",
        "CatID": 69,
        "PriceTo": 2000,
        "CondTypeID": 2,
        "SortID": 3,
        "SellerType": 2,
        "Page": 2,
        "Limit": 100,
    }


def test_brief():
    b = brief(ITEM, "en")
    assert (b["price"], b["old_price"], b["currency"], b["condition"], b["category"], b["seller"]) == (
        3999.0, None, "GEL", "like_new", "Mobile Phones", "Seller",
    )
    assert b["url"] == "https://www.mymarket.ge/en/pr/1/"
    assert brief({**ITEM, "shop": {"title": "Shop"}}, "ka")["seller"] == "Shop"
    assert brief({**ITEM, "has_cond_type": False}, "en")["condition"] is None


def test_attribute_value():
    assert attribute_value({"ViewType": 2, "AttrValID": 5, "ValTitles": "48", "AttrValue": None, "DimTitle": "MP"}) == "48 MP"
    assert attribute_value({"ViewType": 3, "AttrValID": 1, "ValTitles": "x", "AttrValue": None, "DimTitle": ""}) is True
    assert attribute_value({"ViewType": 2, "AttrValID": 0, "ValTitles": None, "AttrValue": None, "DimTitle": "Y."}) is None
