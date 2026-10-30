package com.example.wms.data.remote

// Retrofit service interfaces. Calls throw IOException, SocketTimeoutException,
// retrofit2.HttpException or MalformedResponseException.

interface ProductApi {
    /** GET /products?page=&pageSize= (pages start at 1). */
    suspend fun getProducts(page: Int, pageSize: Int): ProductPageDto

    /** GET /products/{id}/detail */
    suspend fun getProductDetail(productId: String): ProductDetailDto
}

interface OrderApi {
    /** GET /orders?status=open */
    suspend fun getOpenOrders(): List<OrderDto>
}

interface DashboardApi {
    suspend fun getStockSummary(): StockSummaryDto
    suspend fun getOpenOrderCount(): CountDto
    suspend fun getUnreadNotificationCount(): CountDto
}

interface ReceiptApi {
    suspend fun getHeader(receiptId: String): ReceiptHeaderDto
    suspend fun getLines(receiptId: String): List<ReceiptLineDto>
    suspend fun getSupplierPrices(receiptId: String): List<SupplierPriceDto>
}
