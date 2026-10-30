package com.example.wms.data.remote

/** Thrown by the JSON converter when a response does not match the API contract. */
class MalformedResponseException(message: String) : RuntimeException(message)

data class ProductDto(
    val id: String,
    val sku: String,
    val name: String,
    val priceCents: Long,
    val currency: String,
)

data class ProductPageDto(
    val items: List<ProductDto>,
    val page: Int,
    val totalPages: Int,
)

/** Response of GET /products/{id}/detail. */
data class ProductDetailDto(
    /** Identifier of this detail record (pricing snapshot), not of the product. */
    val id: String,
    val productId: String,
    val sku: String,
    val name: String,
    val priceCents: Long,
    val currency: String,
)

data class OrderDto(val id: String, val number: String, val lineCount: Int)

data class StockSummaryDto(val totalSkus: Int, val lowStockSkus: Int)
data class CountDto(val count: Int)

data class ReceiptHeaderDto(val id: String, val supplierName: String)
data class ReceiptLineDto(val id: String, val productId: String, val expectedQuantity: Int)
data class SupplierPriceDto(val productId: String, val priceCents: Long)
