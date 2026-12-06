# mymarket-mcp

MCP server for [mymarket.ge](https://www.mymarket.ge), Georgia's classifieds marketplace. Read-only, no account needed.

| Tool | What it does |
| --- | --- |
| `search_products` | Search by keyword, category, price range, condition, location, seller type; sort and paginate |
| `get_product` | One listing: description, attributes, photos, delivery, installments |
| `list_categories` | Category tree, one level at a time, with listing counts |
| `list_locations` | Cities and regions for the location filter |

All tools take `lang` = `en` (default), `ka` or `ru`.

## Run

```sh
uv run mymarket-mcp
```

Claude Code:

```sh
claude mcp add mymarket -- uv --directory /path/to/mymarket-mcp run mymarket-mcp
```

## Notes

- The API (`api.mymarket.ge`) sits behind Cloudflare. It rejects browser-like and default library user agents and some residential IPs; the server sends its own `mymarket-mcp/0.1` agent, which passes from a datacenter host.
- Seller phone numbers come back masked; the full number needs a signed-in session and is not exposed.
