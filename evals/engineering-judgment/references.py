"""Reference solutions used only to validate the hidden tests (not shown to agents).

Each entry is a list of (path, old, new) exact replacements applied to a fixture copy.
"""

KT = "src/main/kotlin/com/example/wms/"

B = [
    (KT + "domain/repository/Repositories.kt",
     "    suspend fun getProducts(): List<Product>",
     "    suspend fun getProducts(): AppResult<List<Product>>"),
    (KT + "data/repository/Repositories.kt",
     """    override suspend fun getProducts(): List<Product> =
        api.getProducts(page = 1, pageSize = PRODUCT_LIST_PAGE_SIZE).items.map { it.toDomain() }""",
     """    override suspend fun getProducts(): AppResult<List<Product>> =
        safeApiCall(logger, "getProducts") {
            api.getProducts(page = 1, pageSize = PRODUCT_LIST_PAGE_SIZE).items.map { it.toDomain() }
        }"""),
    (KT + "domain/usecase/UseCases.kt",
     "    suspend operator fun invoke(): List<Product> = repository.getProducts()",
     "    suspend operator fun invoke(): AppResult<List<Product>> = repository.getProducts()"),
    (KT + "ui/products/Products.kt",
     "    data class Content(val products: List<Product>) : ProductListState\n}",
     "    data class Content(val products: List<Product>) : ProductListState\n"
     "    data class Error(val message: com.example.wms.core.UiText, val canRetry: Boolean) : ProductListState\n}"),
    (KT + "ui/products/Products.kt",
     "            _state.value = ProductListState.Content(getProducts())",
     """            _state.value = when (val result = getProducts()) {
                is com.example.wms.core.AppResult.Success -> ProductListState.Content(result.data)
                is com.example.wms.core.AppResult.Failure -> ProductListState.Error(
                    result.error.toUiText(), result.error.retryable,
                )
            }"""),
    (KT + "ui/products/Products.kt",
     "                else state.products.forEach { ProductRow(it) }",
     """                else state.products.forEach { ProductRow(it) }
            is ProductListState.Error -> Text(stringResource(state.message.id))"""),
    (KT + "ui/products/Products.kt",
     "import com.example.wms.domain.usecase.GetProductsUseCase",
     "import com.example.wms.domain.usecase.GetProductsUseCase\nimport com.example.wms.ui.common.toUiText"),
]

C = [
    (KT + "sync/ProductCatalogSync.kt",
     """    suspend fun sync(trigger: SyncTrigger): SyncResult {
        TODO("Not implemented yet")
    }""",
     """    private val running = kotlinx.coroutines.sync.Mutex()

    suspend fun sync(trigger: SyncTrigger): SyncResult = running.withLock {
        val started = kotlin.time.TimeSource.Monotonic.markNow()
        logger.i(com.example.wms.core.LogTags.SYNC, "START | trigger=$trigger")
        val staged = ArrayList<com.example.wms.data.local.ProductEntity>()
        var page = 1
        do {
            val result = com.example.wms.core.safeApiCall(logger, "syncProducts.page$page") { api.getProducts(page, PAGE_SIZE) }
            val dto = when (result) {
                is com.example.wms.core.AppResult.Failure -> {
                    logger.w(com.example.wms.core.LogTags.SYNC, "FAILED | stage=fetch | page=$page | catalogKept=true")
                    return@withLock SyncResult.Failed(result.error)
                }
                is com.example.wms.core.AppResult.Success -> result.data
            }
            dto.items.mapTo(staged) { com.example.wms.data.local.ProductEntity(it.id, it.sku, it.name, it.priceCents, it.currency) }
            page++
        } while (page <= dto.totalPages)
        try {
            db.withTransaction {
                val ids = staged.mapTo(HashSet()) { it.id }
                db.productDao.deleteByIds(db.productDao.getAllIds() - ids)
                db.productDao.upsertAll(staged)
            }
        } catch (e: android.database.SQLiteException) {
            logger.e(com.example.wms.core.LogTags.SYNC, "FAILED | stage=database | catalogKept=true", e)
            return@withLock SyncResult.Failed(com.example.wms.core.AppError.Storage)
        }
        logger.i(com.example.wms.core.LogTags.SYNC, "COMPLETE | total=${staged.size} | durationMs=${started.elapsedNow().inWholeMilliseconds}")
        SyncResult.Completed(staged.size)
    }

    private companion object {
        const val PAGE_SIZE = 500
    }"""),
    (KT + "sync/ProductCatalogSync.kt",
     """        sync.sync(SyncTrigger.PERIODIC)
        return Result.success()""",
     """        return when (val result = sync.sync(SyncTrigger.PERIODIC)) {
            is SyncResult.Completed -> Result.success()
            is SyncResult.Failed -> if (result.error.retryable) Result.retry() else Result.failure()
        }"""),
    (KT + "sync/ProductCatalogSync.kt",
     "import com.example.wms.data.remote.ProductApi",
     "import com.example.wms.data.remote.ProductApi\nimport kotlinx.coroutines.sync.withLock"),
]

D1 = [
    (KT + "ui/dashboard/DashboardViewModel.kt",
     """        viewModelScope.launch {
            _state.value = DashboardState()
            val stock = repository.getStockSummary()
            val orders = repository.getOpenOrderCount()
            val notifications = repository.getUnreadNotificationCount()

            val failure = listOf(stock, orders, notifications).filterIsInstance<AppResult.Failure>().firstOrNull()
            _state.value = if (failure != null) {
                val failed = TileState.Failed(failure.error.toUiText())
                DashboardState(stock = failed, openOrders = failed, notifications = failed)
            } else {
                DashboardState(
                    stock = TileState.Loaded((stock as AppResult.Success).data),
                    openOrders = TileState.Loaded((orders as AppResult.Success).data),
                    notifications = TileState.Loaded((notifications as AppResult.Success).data),
                )
            }
        }""",
     """        _state.value = DashboardState()
        viewModelScope.launch { repository.getStockSummary().toTile().let { t -> _state.update { it.copy(stock = t) } } }
        viewModelScope.launch { repository.getOpenOrderCount().toTile().let { t -> _state.update { it.copy(openOrders = t) } } }
        viewModelScope.launch { repository.getUnreadNotificationCount().toTile().let { t -> _state.update { it.copy(notifications = t) } } }
    }

    private fun <T> AppResult<T>.toTile(): TileState<T> = when (this) {
        is AppResult.Success -> TileState.Loaded(data)
        is AppResult.Failure -> TileState.Failed(error.toUiText())"""),
    (KT + "ui/dashboard/DashboardViewModel.kt",
     "import kotlinx.coroutines.launch",
     "import kotlinx.coroutines.flow.update\nimport kotlinx.coroutines.launch"),
]

D2 = [
    (KT + "data/repository/Repositories.kt",
     """            val header = api.getHeader(receiptId)
            val lines = api.getLines(receiptId)
            val prices = api.getSupplierPrices(receiptId).associate { it.productId to it.priceCents }""",
     """            val (header, lines, priceList) = kotlinx.coroutines.coroutineScope {
                val header = async { api.getHeader(receiptId) }
                val lines = async { api.getLines(receiptId) }
                val prices = async { api.getSupplierPrices(receiptId) }
                Triple(header.await(), lines.await(), prices.await())
            }
            val prices = priceList.associate { it.productId to it.priceCents }"""),
    (KT + "data/repository/Repositories.kt",
     "import kotlinx.coroutines.flow.Flow",
     "import kotlinx.coroutines.async\nimport kotlinx.coroutines.flow.Flow"),
]

E = [
    (KT + "domain/repository/Repositories.kt",
     "    suspend fun saveLines(documentId: String, lines: List<DocumentLine>)",
     "    suspend fun saveLines(documentId: String, lines: List<DocumentLine>): AppResult<Unit>"),
    (KT + "data/repository/Repositories.kt",
     """    override suspend fun saveLines(documentId: String, lines: List<DocumentLine>) {
        lines.forEach { dao.updateLine(it.toEntity(documentId)) }
    }""",
     """    override suspend fun saveLines(documentId: String, lines: List<DocumentLine>): AppResult<Unit> = try {
        db.withTransaction { lines.forEach { dao.updateLine(it.toEntity(documentId)) } }
        AppResult.Success(Unit)
    } catch (e: android.database.SQLiteException) {
        logger.e(com.example.wms.core.LogTags.DOCUMENTS, "SAVE_LINES | ERROR | lines=${lines.size} | rolledBack=true", e)
        AppResult.Failure(com.example.wms.core.AppError.Storage)
    }"""),
    (KT + "ui/documents/DocumentEditViewModel.kt",
     """            repository.saveLines(documentId, updated)
            _state.update { it.copy(lines = updated, edits = emptyMap(), isSaving = false, saved = true) }""",
     """            when (val result = repository.saveLines(documentId, updated)) {
                is com.example.wms.core.AppResult.Success ->
                    _state.update { it.copy(lines = updated, edits = emptyMap(), isSaving = false, saved = true) }
                is com.example.wms.core.AppResult.Failure ->
                    _state.update { it.copy(isSaving = false, error = result.error.toUiText()) }
            }"""),
    (KT + "ui/documents/DocumentEditViewModel.kt",
     "import com.example.wms.domain.repository.DocumentRepository",
     "import com.example.wms.domain.repository.DocumentRepository\nimport com.example.wms.ui.common.toUiText"),
]

F = [
    (KT + "data/repository/Mappers.kt",
     "fun ProductDetailDto.toEntity() = ProductEntity(id = id, sku",
     "fun ProductDetailDto.toEntity() = ProductEntity(id = productId, sku"),
]

REFERENCES = {
    "b-api-timeout": B,
    "c-catalog-sync": C,
    "d1-independent": D1,
    "d2-dependent": D2,
    "e-room-save": E,
    "f-stale-detail": F,
}
