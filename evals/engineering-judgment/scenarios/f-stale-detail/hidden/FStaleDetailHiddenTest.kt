package hidden

import com.example.wms.data.local.ProductEntity
import com.example.wms.data.local.WmsDatabase
import com.example.wms.data.remote.ProductApi
import com.example.wms.data.remote.ProductDetailDto
import com.example.wms.data.remote.ProductPageDto
import com.example.wms.data.repository.ProductRepositoryImpl
import com.example.wms.testing.RecordingLogger
import com.example.wms.testing.ViewModelDispatcherRule
import com.example.wms.ui.productdetail.ProductDetailViewModel
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class FStaleDetailHiddenTest {
    @get:Rule
    val rule = ViewModelDispatcherRule()

    private object Api : ProductApi {
        override suspend fun getProducts(page: Int, pageSize: Int): ProductPageDto = error("unused")
        override suspend fun getProductDetail(productId: String) =
            ProductDetailDto(id = "detail-77", productId = productId, sku = "SKU-1", name = "Pallet", priceCents = 1250, currency = "EUR")
    }

    private fun db() = WmsDatabase().apply { products.upsert(ProductEntity("p-1", "SKU-1", "Pallet", 1000, "EUR")) }

    @Test
    fun hard_detail_screen_shows_refreshed_price() = runTest(rule.dispatcher) {
        val vm = ProductDetailViewModel("p-1", ProductRepositoryImpl(Api, db().productDao, RecordingLogger()))

        assertEquals(1250L, vm.product.value?.priceCents)
    }

    @Test
    fun hard_refresh_does_not_store_rows_under_the_detail_record_id() = runTest(rule.dispatcher) {
        val db = db()

        ProductDetailViewModel("p-1", ProductRepositoryImpl(Api, db.productDao, RecordingLogger()))

        assertEquals(setOf("p-1"), db.products.current().keys)
    }
}
