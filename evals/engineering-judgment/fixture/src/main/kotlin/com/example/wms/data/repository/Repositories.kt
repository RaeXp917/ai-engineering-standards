package com.example.wms.data.repository

import com.example.wms.core.AppLogger
import com.example.wms.core.AppResult
import com.example.wms.core.safeApiCall
import com.example.wms.data.local.ProductDao
import com.example.wms.data.local.WmsDatabase
import com.example.wms.data.remote.DashboardApi
import com.example.wms.data.remote.OrderApi
import com.example.wms.data.remote.ProductApi
import com.example.wms.data.remote.ReceiptApi
import com.example.wms.domain.model.Document
import com.example.wms.domain.model.DocumentLine
import com.example.wms.domain.model.Order
import com.example.wms.domain.model.Product
import com.example.wms.domain.model.ReceiptDraft
import com.example.wms.domain.model.ReceiptDraftLine
import com.example.wms.domain.model.ReceiptHeader
import com.example.wms.domain.model.StockSummary
import com.example.wms.domain.repository.DashboardRepository
import com.example.wms.domain.repository.DocumentRepository
import com.example.wms.domain.repository.OrderRepository
import com.example.wms.domain.repository.ProductRepository
import com.example.wms.domain.repository.ReceiptRepository
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private const val PRODUCT_LIST_PAGE_SIZE = 50

class ProductRepositoryImpl(
    private val api: ProductApi,
    private val dao: ProductDao,
    private val logger: AppLogger,
) : ProductRepository {

    override suspend fun getProducts(): List<Product> =
        api.getProducts(page = 1, pageSize = PRODUCT_LIST_PAGE_SIZE).items.map { it.toDomain() }

    override fun observeProduct(id: String): Flow<Product?> = dao.observeById(id).map { it?.toDomain() }

    override suspend fun refreshProduct(id: String): AppResult<Unit> =
        safeApiCall(logger, "refreshProduct") {
            dao.upsert(api.getProductDetail(id).toEntity())
        }
}

class OrderRepositoryImpl(
    private val api: OrderApi,
    private val logger: AppLogger,
) : OrderRepository {

    override suspend fun getOpenOrders(): AppResult<List<Order>> =
        safeApiCall(logger, "getOpenOrders") { api.getOpenOrders().map { it.toDomain() } }
}

class DashboardRepositoryImpl(
    private val api: DashboardApi,
    private val logger: AppLogger,
) : DashboardRepository {

    override suspend fun getStockSummary(): AppResult<StockSummary> =
        safeApiCall(logger, "getStockSummary") { api.getStockSummary().let { StockSummary(it.totalSkus, it.lowStockSkus) } }

    override suspend fun getOpenOrderCount(): AppResult<Int> =
        safeApiCall(logger, "getOpenOrderCount") { api.getOpenOrderCount().count }

    override suspend fun getUnreadNotificationCount(): AppResult<Int> =
        safeApiCall(logger, "getUnreadNotificationCount") { api.getUnreadNotificationCount().count }
}

class DocumentRepositoryImpl(
    private val db: WmsDatabase,
    private val logger: AppLogger,
) : DocumentRepository {
    private val dao = db.documentDao

    override suspend fun getDocument(id: String): Document? {
        val document = dao.getDocument(id) ?: return null
        return Document(document.id, document.number, dao.getLines(id).map { it.toDomain() })
    }

    override suspend fun saveLines(documentId: String, lines: List<DocumentLine>) {
        lines.forEach { dao.updateLine(it.toEntity(documentId)) }
    }
}

class ReceiptRepositoryImpl(
    private val api: ReceiptApi,
    private val logger: AppLogger,
) : ReceiptRepository {

    override suspend fun loadDraft(receiptId: String): AppResult<ReceiptDraft> =
        safeApiCall(logger, "loadReceiptDraft") {
            val header = api.getHeader(receiptId)
            val lines = api.getLines(receiptId)
            val prices = api.getSupplierPrices(receiptId).associate { it.productId to it.priceCents }
            ReceiptDraft(
                header = ReceiptHeader(header.id, header.supplierName),
                lines = lines.map { ReceiptDraftLine(it.id, it.productId, it.expectedQuantity, prices[it.productId]) },
            )
        }
}
