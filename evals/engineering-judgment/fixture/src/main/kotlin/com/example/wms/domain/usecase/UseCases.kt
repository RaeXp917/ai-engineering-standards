package com.example.wms.domain.usecase

import com.example.wms.core.AppResult
import com.example.wms.domain.model.Order
import com.example.wms.domain.model.Product
import com.example.wms.domain.repository.OrderRepository
import com.example.wms.domain.repository.ProductRepository

class GetProductsUseCase(private val repository: ProductRepository) {
    suspend operator fun invoke(): List<Product> = repository.getProducts()
}

class GetOpenOrdersUseCase(private val repository: OrderRepository) {
    suspend operator fun invoke(): AppResult<List<Order>> = repository.getOpenOrders()
}
