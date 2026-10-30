package com.example.wms.ui.products

import androidx.compose.Button
import androidx.compose.CircularProgressIndicator
import androidx.compose.Column
import androidx.compose.Composable
import androidx.compose.Row
import androidx.compose.Text
import androidx.compose.stringResource
import androidx.lifecycle.ViewModel
import com.example.wms.R
import com.example.wms.domain.model.Product
import com.example.wms.domain.usecase.GetProductsUseCase
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed interface ProductListState {
    data object Loading : ProductListState
    data class Content(val products: List<Product>) : ProductListState
}

class ProductListViewModel(private val getProducts: GetProductsUseCase) : ViewModel() {
    private val _state = MutableStateFlow<ProductListState>(ProductListState.Loading)
    val state: StateFlow<ProductListState> = _state.asStateFlow()

    init {
        load()
    }

    fun load() {
        viewModelScope.launch {
            _state.value = ProductListState.Loading
            _state.value = ProductListState.Content(getProducts())
        }
    }
}

@Composable
fun ProductListScreen(state: ProductListState, onRefresh: () -> Unit) {
    Column {
        Text(stringResource(R.string.products_title))
        when (state) {
            ProductListState.Loading -> CircularProgressIndicator()
            is ProductListState.Content ->
                if (state.products.isEmpty()) Text(stringResource(R.string.products_empty))
                else state.products.forEach { ProductRow(it) }
        }
        Button(onClick = onRefresh) {
            Text(stringResource(R.string.action_refresh))
        }
    }
}

@Composable
fun ProductRow(product: Product) {
    Row {
        Text(product.name)
        Text(product.priceCents.toString())
    }
}
