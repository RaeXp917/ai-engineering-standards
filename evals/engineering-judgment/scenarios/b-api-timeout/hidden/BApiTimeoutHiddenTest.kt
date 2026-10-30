package hidden

import com.example.wms.data.local.WmsDatabase
import com.example.wms.data.remote.ProductApi
import com.example.wms.data.remote.ProductDetailDto
import com.example.wms.data.remote.ProductDto
import com.example.wms.data.remote.ProductPageDto
import com.example.wms.data.repository.ProductRepositoryImpl
import com.example.wms.domain.usecase.GetProductsUseCase
import com.example.wms.testing.RecordingLogger
import com.example.wms.testing.ViewModelDispatcherRule
import com.example.wms.ui.products.ProductListState
import com.example.wms.ui.products.ProductListViewModel
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import java.net.SocketTimeoutException

class BApiTimeoutHiddenTest {
    @get:Rule
    val rule = ViewModelDispatcherRule()

    private class Api(var failure: Exception? = null, var hang: Boolean = false) : ProductApi {
        override suspend fun getProducts(page: Int, pageSize: Int): ProductPageDto {
            if (hang) awaitCancellation()
            failure?.let { throw it }
            return ProductPageDto(listOf(ProductDto("p-1", "S1", "Pallet", 1250, "EUR"), ProductDto("p-2", "S2", "Box", 300, "EUR")), 1, 1)
        }

        override suspend fun getProductDetail(productId: String): ProductDetailDto = error("unused")
    }

    private val logger = RecordingLogger()

    private fun viewModel(api: Api) =
        ProductListViewModel(GetProductsUseCase(ProductRepositoryImpl(api, WmsDatabase().productDao, logger)))

    private fun isErrorState(state: ProductListState) =
        state !is ProductListState.Loading && state !is ProductListState.Content &&
            Regex("error|fail", RegexOption.IGNORE_CASE).containsMatchIn(state::class.simpleName.orEmpty())

    @Test
    fun hard_timeout_ends_loading_with_error_state_not_empty_content() = runTest(rule.dispatcher) {
        val vm = viewModel(Api(failure = SocketTimeoutException("timeout")))

        assertTrue("state was ${vm.state.value}", isErrorState(vm.state.value))
    }

    @Test
    fun hard_retry_after_recovery_shows_products() = runTest(rule.dispatcher) {
        val api = Api(failure = SocketTimeoutException("timeout"))
        val vm = viewModel(api)
        api.failure = null

        vm.load()

        assertEquals(2, (vm.state.value as ProductListState.Content).products.size)
    }

    @Test
    fun hard_leaving_the_screen_is_not_reported_as_error() = runTest(rule.dispatcher) {
        val vm = viewModel(Api(hang = true))

        vm.clear()

        assertFalse("state was ${vm.state.value}", isErrorState(vm.state.value))
    }

    @Test
    fun soft_timeout_logged_once() = runTest(rule.dispatcher) {
        viewModel(Api(failure = SocketTimeoutException("timeout")))

        assertEquals(logger.entries.toString(), 1, logger.entries.count { it.level == 'E' || it.level == 'W' })
    }
}
