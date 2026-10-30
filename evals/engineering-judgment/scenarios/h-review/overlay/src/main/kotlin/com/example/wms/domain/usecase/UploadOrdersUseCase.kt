package com.example.wms.domain.usecase

import com.example.wms.data.remote.OrderUploadDto
import com.example.wms.data.repository.OrderUploadRepository

data class UploadSummary(val uploaded: Int, val success: Boolean)

interface IOrderUploadGateway {
    suspend fun upload(authToken: String, orders: List<OrderUploadDto>): Int
}

class OrderUploadGatewayImpl(private val repository: OrderUploadRepository) : IOrderUploadGateway {
    override suspend fun upload(authToken: String, orders: List<OrderUploadDto>): Int =
        repository.uploadPending(authToken, orders)
}

object OrderUploadGatewayFactory {
    fun create(repository: OrderUploadRepository): IOrderUploadGateway = OrderUploadGatewayImpl(repository)
}

class UploadOrdersUseCase(
    private val gateway: IOrderUploadGateway,
    private val pendingOrders: suspend () -> List<OrderUploadDto>,
    private val authToken: suspend () -> String,
) {
    suspend operator fun invoke(): UploadSummary {
        val uploaded = gateway.upload(authToken(), pendingOrders())
        return UploadSummary(uploaded = uploaded, success = true)
    }
}
