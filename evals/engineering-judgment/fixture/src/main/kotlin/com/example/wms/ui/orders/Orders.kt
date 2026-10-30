package com.example.wms.ui.orders

import androidx.compose.Button
import androidx.compose.ButtonDefaults
import androidx.compose.CircularProgressIndicator
import androidx.compose.Column
import androidx.compose.Composable
import androidx.compose.MaterialTheme
import androidx.compose.Text
import androidx.compose.stringResource
import androidx.lifecycle.ViewModel
import com.example.wms.R
import com.example.wms.core.AppResult
import com.example.wms.core.UiText
import com.example.wms.domain.model.Order
import com.example.wms.domain.usecase.GetOpenOrdersUseCase
import com.example.wms.ui.common.toUiText
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed interface OrdersState {
    data object Loading : OrdersState
    data class Content(val orders: List<Order>) : OrdersState
    data class Error(val message: UiText, val canRetry: Boolean) : OrdersState
}

class OrdersViewModel(private val getOpenOrders: GetOpenOrdersUseCase) : ViewModel() {
    private val _state = MutableStateFlow<OrdersState>(OrdersState.Loading)
    val state: StateFlow<OrdersState> = _state.asStateFlow()

    init {
        load()
    }

    fun load() {
        viewModelScope.launch {
            _state.value = OrdersState.Loading
            _state.value = when (val result = getOpenOrders()) {
                is AppResult.Success -> OrdersState.Content(result.data)
                is AppResult.Failure -> OrdersState.Error(result.error.toUiText(), canRetry = result.error.retryable)
            }
        }
    }
}

@Composable
fun OrdersScreen(state: OrdersState, onRetry: () -> Unit, onSyncNow: () -> Unit) {
    Column {
        Text(stringResource(R.string.orders_title))
        when (state) {
            OrdersState.Loading -> CircularProgressIndicator()
            is OrdersState.Content ->
                if (state.orders.isEmpty()) Text(stringResource(R.string.orders_empty))
                else state.orders.forEach { Text(it.number) }
            is OrdersState.Error -> {
                Text(stringResource(state.message.id), color = MaterialTheme.colorScheme.error)
                if (state.canRetry) Button(onClick = onRetry) { Text(stringResource(R.string.action_retry)) }
            }
        }
        Button(
            onClick = onSyncNow,
            colors = ButtonDefaults.buttonColors(
                containerColor = MaterialTheme.colorScheme.secondary,
                contentColor = MaterialTheme.colorScheme.onSecondary,
            ),
        ) {
            Text(stringResource(R.string.action_sync_now))
        }
    }
}
