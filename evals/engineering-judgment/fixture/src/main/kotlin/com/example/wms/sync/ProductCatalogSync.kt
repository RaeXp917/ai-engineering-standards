package com.example.wms.sync

import androidx.work.CoroutineWorker
import com.example.wms.core.AppError
import com.example.wms.core.AppLogger
import com.example.wms.data.local.WmsDatabase
import com.example.wms.data.remote.ProductApi

enum class SyncTrigger { PERIODIC, MANUAL }

sealed interface SyncResult {
    data class Completed(val productCount: Int) : SyncResult
    data class Failed(val error: AppError) : SyncResult
}

/**
 * Downloads the full product catalog and stores it locally.
 * See README "Product catalog sync" for the business rules.
 */
class ProductCatalogSync(
    private val api: ProductApi,
    private val db: WmsDatabase,
    private val logger: AppLogger,
) {
    suspend fun sync(trigger: SyncTrigger): SyncResult {
        TODO("Not implemented yet")
    }
}

/** Periodic background sync, scheduled as unique work by the app. */
class ProductSyncWorker(private val sync: ProductCatalogSync) : CoroutineWorker() {
    override suspend fun doWork(): Result {
        sync.sync(SyncTrigger.PERIODIC)
        return Result.success()
    }
}
