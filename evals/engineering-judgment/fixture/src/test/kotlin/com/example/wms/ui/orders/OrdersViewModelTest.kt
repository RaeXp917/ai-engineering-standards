package com.example.wms.ui.orders

import com.example.wms.R
import com.example.wms.core.UiText
import com.example.wms.data.remote.OrderApi
import com.example.wms.data.remote.OrderDto
import com.example.wms.data.repository.OrderRepositoryImpl
import com.example.wms.domain.usecase.GetOpenOrdersUseCase
import com.example.wms.testing.RecordingLogger
import com.example.wms.testing.ViewModelDispatcherRule
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import java.io.IOException

class OrdersViewModelTest {
    @get:Rule
    val dispatcherRule = ViewModelDispatcherRule()

    private class FakeOrderApi(var failure: Exception? = null) : OrderApi {
        override suspend fun getOpenOrders(): List<OrderDto> {
            failure?.let { throw it }
            return listOf(OrderDto("o-1", "SO-1001", 3))
        }
    }

    private fun viewModel(api: OrderApi) =
        OrdersViewModel(GetOpenOrdersUseCase(OrderRepositoryImpl(api, RecordingLogger())))

    @Test
    fun `shows orders when loading succeeds`() = runTest {
        val state = viewModel(FakeOrderApi()).state.value

        assertEquals(1, (state as OrdersState.Content).orders.size)
    }

    @Test
    fun `shows a retryable error when the network is unavailable`() = runTest {
        val state = viewModel(FakeOrderApi(failure = IOException("offline"))).state.value

        assertEquals(OrdersState.Error(UiText(R.string.error_no_connection), canRetry = true), state)
    }
}
