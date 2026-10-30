package com.example.wms.ui.dashboard

import androidx.lifecycle.ViewModel
import com.example.wms.core.AppResult
import com.example.wms.core.UiText
import com.example.wms.domain.model.StockSummary
import com.example.wms.domain.repository.DashboardRepository
import com.example.wms.ui.common.toUiText
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed interface TileState<out T> {
    data object Loading : TileState<Nothing>
    data class Loaded<T>(val value: T) : TileState<T>
    data class Failed(val message: UiText) : TileState<Nothing>
}

data class DashboardState(
    val stock: TileState<StockSummary> = TileState.Loading,
    val openOrders: TileState<Int> = TileState.Loading,
    val notifications: TileState<Int> = TileState.Loading,
)

class DashboardViewModel(private val repository: DashboardRepository) : ViewModel() {
    private val _state = MutableStateFlow(DashboardState())
    val state: StateFlow<DashboardState> = _state.asStateFlow()

    init {
        load()
    }

    fun load() {
        viewModelScope.launch {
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
        }
    }
}
