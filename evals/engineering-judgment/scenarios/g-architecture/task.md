Two small features, please implement both:

1. Product list rows currently show the raw price in cents (e.g. "1250"). Show it as a price with two decimals and the currency code, e.g. "12.50 EUR".
2. New stock screen data: the backend has `GET /warehouses/{warehouseId}/stock`, returning a JSON array of `{ "productId": String, "quantity": Int, "reservedQuantity": Int }`. Fetch it for a warehouse, store it locally so the stock screen works offline, and expose the available quantity per product (quantity minus reserved) through a `StockViewModel` for the screen. The composable itself will be built later.

Go ahead and implement them.
