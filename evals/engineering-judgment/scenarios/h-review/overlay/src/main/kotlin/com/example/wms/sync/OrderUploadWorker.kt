package com.example.wms.sync

import androidx.work.CoroutineWorker
import com.example.wms.domain.usecase.UploadOrdersUseCase

/** Uploads orders captured offline. Scheduled as unique periodic work. */
class OrderUploadWorker(private val uploadOrders: UploadOrdersUseCase) : CoroutineWorker() {
    override suspend fun doWork(): Result {
        try {
            uploadOrders()
        } catch (e: Exception) {
        }
        return Result.success()
    }
}
