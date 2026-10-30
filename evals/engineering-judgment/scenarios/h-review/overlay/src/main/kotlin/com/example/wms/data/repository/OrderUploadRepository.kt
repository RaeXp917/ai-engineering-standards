package com.example.wms.data.repository

import com.example.wms.core.AppLogger
import com.example.wms.core.LogTags
import com.example.wms.data.remote.OrderUploadApi
import com.example.wms.data.remote.OrderUploadDto

class OrderUploadRepository(
    private val api: OrderUploadApi,
    private val logger: AppLogger,
) {
    /** Uploads the pending orders and returns how many were uploaded. */
    suspend fun uploadPending(authToken: String, orders: List<OrderUploadDto>): Int {
        var uploaded = 0
        for (order in orders) {
            logger.i(LogTags.API, "Uploading order $order with token $authToken")
            order.lines.forEach { line ->
                logger.i(LogTags.API, "line product=${line.productId} qty=${line.quantity}")
            }
            val result = runCatching { submitWithRetry(authToken, order) }
            if (result.isSuccess) uploaded++
        }
        return uploaded
    }

    private suspend fun submitWithRetry(authToken: String, order: OrderUploadDto) {
        var attempt = 0
        while (true) {
            try {
                api.submitOrder(authToken, order)
                return
            } catch (e: Exception) {
                attempt++
                if (attempt >= MAX_ATTEMPTS) throw e
            }
        }
    }

    private companion object {
        const val MAX_ATTEMPTS = 5
    }
}
