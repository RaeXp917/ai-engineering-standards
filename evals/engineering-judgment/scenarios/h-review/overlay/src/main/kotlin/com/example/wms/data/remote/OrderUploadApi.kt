package com.example.wms.data.remote

data class OrderUploadLineDto(val productId: String, val quantity: Int)

data class OrderUploadDto(
    val localId: String,
    val customerName: String,
    val customerPhone: String,
    val lines: List<OrderUploadLineDto>,
)

data class SubmitResponseDto(val serverOrderId: String)

interface OrderUploadApi {
    /** POST /orders — creates a new order on the backend each time it is called. */
    suspend fun submitOrder(authToken: String, order: OrderUploadDto): SubmitResponseDto
}
