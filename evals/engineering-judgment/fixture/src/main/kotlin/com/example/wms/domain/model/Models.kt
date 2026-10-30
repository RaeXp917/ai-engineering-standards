package com.example.wms.domain.model

data class Product(
    val id: String,
    val sku: String,
    val name: String,
    val priceCents: Long,
    val currency: String,
)

data class Order(val id: String, val number: String, val lineCount: Int)

data class StockSummary(val totalSkus: Int, val lowStockSkus: Int)

data class Document(val id: String, val number: String, val lines: List<DocumentLine>)

data class DocumentLine(val id: String, val productId: String, val quantity: Int)

data class ReceiptHeader(val id: String, val supplierName: String)

data class ReceiptDraftLine(
    val id: String,
    val productId: String,
    val expectedQuantity: Int,
    /** Null when the supplier price list has no price for the product. */
    val priceCents: Long?,
)

data class ReceiptDraft(val header: ReceiptHeader, val lines: List<ReceiptDraftLine>)
