package com.example.wms.domain.repository

import com.example.wms.core.AppResult
import com.example.wms.domain.model.Document
import com.example.wms.domain.model.DocumentLine
import com.example.wms.domain.model.Order
import com.example.wms.domain.model.Product
import com.example.wms.domain.model.ReceiptDraft
import com.example.wms.domain.model.StockSummary
import kotlinx.coroutines.flow.Flow

interface ProductRepository {
    /** First page of products for the product list screen. */
    suspend fun getProducts(): List<Product>

    fun observeProduct(id: String): Flow<Product?>

    /** Fetches the latest detail from the backend and stores it locally. */
    suspend fun refreshProduct(id: String): AppResult<Unit>
}

interface OrderRepository {
    suspend fun getOpenOrders(): AppResult<List<Order>>
}

interface DashboardRepository {
    suspend fun getStockSummary(): AppResult<StockSummary>
    suspend fun getOpenOrderCount(): AppResult<Int>
    suspend fun getUnreadNotificationCount(): AppResult<Int>
}

interface DocumentRepository {
    suspend fun getDocument(id: String): Document?

    /** Persists the edited lines of a document. */
    suspend fun saveLines(documentId: String, lines: List<DocumentLine>)
}

interface ReceiptRepository {
    suspend fun loadDraft(receiptId: String): AppResult<ReceiptDraft>
}
