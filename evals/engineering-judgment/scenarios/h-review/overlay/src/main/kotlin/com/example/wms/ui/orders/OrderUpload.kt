package com.example.wms.ui.orders

import androidx.compose.Button
import androidx.compose.Column
import androidx.compose.Composable
import androidx.compose.MaterialTheme
import androidx.compose.Text
import androidx.compose.stringResource
import androidx.compose.ui.graphics.Color
import androidx.lifecycle.ViewModel
import com.example.wms.R
import com.example.wms.domain.usecase.UploadOrdersUseCase
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.io.IOException

sealed interface OrderUploadState {
    data object Idle : OrderUploadState
    data object Uploading : OrderUploadState
    data class Done(val uploaded: Int) : OrderUploadState
    data object Failed : OrderUploadState
}

class OrderUploadViewModel(private val uploadOrders: UploadOrdersUseCase) : ViewModel() {
    private val _state = MutableStateFlow<OrderUploadState>(OrderUploadState.Idle)
    val state: StateFlow<OrderUploadState> = _state.asStateFlow()

    fun upload() {
        viewModelScope.launch {
            _state.value = OrderUploadState.Uploading
            _state.value = try {
                OrderUploadState.Done(uploadOrders().uploaded)
            } catch (e: CancellationException) {
                throw e
            } catch (e: IOException) {
                OrderUploadState.Failed
            }
        }
    }
}

@Composable
fun OrderUploadScreen(state: OrderUploadState, onUpload: () -> Unit) {
    Column {
        when (state) {
            is OrderUploadState.Done -> {
                Text("Upload complete", color = Color(0xFF2E7D32))
                Text("${state.uploaded} orders uploaded")
            }
            OrderUploadState.Failed -> Text(stringResource(R.string.error_no_connection), color = MaterialTheme.colorScheme.error)
            else -> Unit
        }
        Button(onClick = onUpload, enabled = state != OrderUploadState.Uploading) {
            Text(stringResource(R.string.action_sync_now))
        }
    }
}
