package com.example.wms.data.repository

import com.example.wms.data.local.DocumentLineEntity
import com.example.wms.data.local.ProductEntity
import com.example.wms.data.remote.OrderDto
import com.example.wms.data.remote.ProductDetailDto
import com.example.wms.data.remote.ProductDto
import com.example.wms.domain.model.DocumentLine
import com.example.wms.domain.model.Order
import com.example.wms.domain.model.Product

fun ProductDto.toDomain() = Product(id = id, sku = sku, name = name, priceCents = priceCents, currency = currency)

fun ProductDto.toEntity() = ProductEntity(id = id, sku = sku, name = name, priceCents = priceCents, currency = currency)

fun ProductDetailDto.toEntity() = ProductEntity(id = id, sku = sku, name = name, priceCents = priceCents, currency = currency)

fun ProductEntity.toDomain() = Product(id = id, sku = sku, name = name, priceCents = priceCents, currency = currency)

fun OrderDto.toDomain() = Order(id = id, number = number, lineCount = lineCount)

fun DocumentLineEntity.toDomain() = DocumentLine(id = id, productId = productId, quantity = quantity)

fun DocumentLine.toEntity(documentId: String) =
    DocumentLineEntity(id = id, documentId = documentId, productId = productId, quantity = quantity)
