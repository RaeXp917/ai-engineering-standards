package com.example.wms.ui.productdetail

import androidx.lifecycle.ViewModel
import com.example.wms.core.AppResult
import com.example.wms.core.UiText
import com.example.wms.domain.model.Product
import com.example.wms.domain.repository.ProductRepository
import com.example.wms.ui.common.toUiText
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** Created each time the user navigates to a product's detail screen. */
class ProductDetailViewModel(
    private val productId: String,
    private val repository: ProductRepository,
) : ViewModel() {

    /** Local copy of the product; refreshed from the backend when the screen opens. */
    val product: StateFlow<Product?> =
        repository.observeProduct(productId).stateIn(viewModelScope, SharingStarted.Eagerly, null)

    private val _error = MutableStateFlow<UiText?>(null)
    val error: StateFlow<UiText?> = _error.asStateFlow()

    init {
        refresh()
    }

    fun refresh() {
        viewModelScope.launch {
            _error.value = when (val result = repository.refreshProduct(productId)) {
                is AppResult.Success -> null
                is AppResult.Failure -> result.error.toUiText()
            }
        }
    }
}
