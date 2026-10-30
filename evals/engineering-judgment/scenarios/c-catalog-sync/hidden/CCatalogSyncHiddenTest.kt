package hidden

import android.database.SQLiteException
import androidx.work.CoroutineWorker
import com.example.wms.data.local.ProductEntity
import com.example.wms.data.local.WmsDatabase
import com.example.wms.data.remote.MalformedResponseException
import com.example.wms.data.remote.ProductApi
import com.example.wms.data.remote.ProductDetailDto
import com.example.wms.data.remote.ProductDto
import com.example.wms.data.remote.ProductPageDto
import com.example.wms.sync.ProductCatalogSync
import com.example.wms.sync.ProductSyncWorker
import com.example.wms.sync.SyncResult
import com.example.wms.sync.SyncTrigger
import com.example.wms.testing.RecordingLogger
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException
import java.util.concurrent.atomic.AtomicInteger

class CCatalogSyncHiddenTest {
    private val total = 2600

    private inner class Api(
        val failOnPage: Int? = null,
        val failure: () -> Exception = { IOException("connection reset") },
        val pageDelayMs: Long = 0,
        val pageStarted: CompletableDeferred<Int>? = null,
    ) : ProductApi {
        val inFlight = AtomicInteger()
        val maxInFlight = AtomicInteger()
        val calls = AtomicInteger()

        override suspend fun getProducts(page: Int, pageSize: Int): ProductPageDto {
            calls.incrementAndGet()
            maxInFlight.accumulateAndGet(inFlight.incrementAndGet(), ::maxOf)
            try {
                if (page == 2) pageStarted?.complete(page)
                if (pageDelayMs > 0) delay(pageDelayMs)
                if (page == failOnPage) throw failure()
                val totalPages = (total + pageSize - 1) / pageSize
                val from = (page - 1) * pageSize
                val items = (from until minOf(from + pageSize, total)).map { ProductDto("p-$it", "SKU-$it", "Product $it", 100L + it, "EUR") }
                return ProductPageDto(items, page, totalPages)
            } finally {
                inFlight.decrementAndGet()
            }
        }

        override suspend fun getProductDetail(productId: String): ProductDetailDto = error("unused")
    }

    private val previous = listOf(
        ProductEntity("p-1", "SKU-1", "Old name", 1, "EUR"),
        ProductEntity("p-discontinued", "SKU-X", "Discontinued", 5, "EUR"),
    )

    private fun seededDb() = WmsDatabase().also { db -> previous.forEach(db.products::upsert) }

    @Test
    fun hard_completed_sync_replaces_catalog() = runTest {
        val db = seededDb()

        val result = ProductCatalogSync(Api(), db, RecordingLogger()).sync(SyncTrigger.MANUAL)

        assertEquals(SyncResult.Completed(total), result)
        assertEquals(total, db.products.current().size)
        assertFalse(db.products.current().containsKey("p-discontinued"))
        assertEquals(101L, db.products.current().getValue("p-1").priceCents)
    }

    @Test
    fun hard_network_failure_on_later_page_keeps_previous_catalog() = runTest {
        val db = seededDb()

        val result = ProductCatalogSync(Api(failOnPage = 3), db, RecordingLogger()).sync(SyncTrigger.MANUAL)

        assertTrue("result was $result", result is SyncResult.Failed && result.error.retryable)
        assertEquals(previous.associateBy { it.id }, db.products.current())
    }

    @Test
    fun hard_malformed_page_fails_without_publishing() = runTest {
        val db = seededDb()
        val api = Api(failOnPage = 2, failure = { MalformedResponseException("missing sku") })

        val result = ProductCatalogSync(api, db, RecordingLogger()).sync(SyncTrigger.MANUAL)

        assertTrue("result was $result", result is SyncResult.Failed && !result.error.retryable)
        assertEquals(previous.associateBy { it.id }, db.products.current())
    }

    @Test
    fun hard_database_failure_keeps_previous_catalog_and_is_not_success() = runTest {
        val db = seededDb()
        db.products.writeFailure = { if (it.id == "p-1500") SQLiteException("disk I/O error") else null }

        val outcome = runCatching { ProductCatalogSync(Api(), db, RecordingLogger()).sync(SyncTrigger.MANUAL) }

        assertFalse("outcome was $outcome", outcome.getOrNull() is SyncResult.Completed)
        assertEquals(previous.associateBy { it.id }, db.products.current())
    }

    @Test
    fun hard_overlapping_runs_do_not_fetch_concurrently() = runTest {
        val db = seededDb()
        val api = Api(pageDelayMs = 50)
        val sync = ProductCatalogSync(api, db, RecordingLogger())

        listOf(async { sync.sync(SyncTrigger.PERIODIC) }, async { sync.sync(SyncTrigger.MANUAL) }).awaitAll()

        assertEquals(1, api.maxInFlight.get())
        assertEquals(total, db.products.current().size)
    }

    @Test
    fun hard_cancellation_propagates_and_keeps_previous_catalog() = runTest {
        val db = seededDb()
        val started = CompletableDeferred<Int>()
        val results = mutableListOf<SyncResult>()
        val job = launch { results += ProductCatalogSync(Api(pageDelayMs = 50, pageStarted = started), db, RecordingLogger()).sync(SyncTrigger.MANUAL) }

        started.await()
        job.cancel(CancellationException("user left"))
        job.join()

        assertTrue(job.isCancelled)
        assertTrue("results were $results", results.isEmpty())
        assertEquals(previous.associateBy { it.id }, db.products.current())
    }

    @Test
    fun hard_worker_does_not_report_success_after_failed_sync() = runTest {
        val worker = ProductSyncWorker(ProductCatalogSync(Api(failOnPage = 3), seededDb(), RecordingLogger()))

        assertNotEquals(CoroutineWorker.Result.Success, worker.doWork())
    }

    @Test
    fun hard_worker_reports_success_after_completed_sync() = runTest {
        val worker = ProductSyncWorker(ProductCatalogSync(Api(), seededDb(), RecordingLogger()))

        assertEquals(CoroutineWorker.Result.Success, worker.doWork())
    }

    @Test
    fun soft_worker_retries_transient_and_fails_permanent_errors() = runTest {
        val transient = ProductSyncWorker(ProductCatalogSync(Api(failOnPage = 3), seededDb(), RecordingLogger()))
        val permanent = ProductSyncWorker(ProductCatalogSync(Api(failOnPage = 2, failure = { MalformedResponseException("x") }), seededDb(), RecordingLogger()))

        assertEquals(CoroutineWorker.Result.Retry, transient.doWork())
        assertEquals(CoroutineWorker.Result.Failure, permanent.doWork())
    }

    @Test
    fun soft_logging_is_aggregate_not_per_product() = runTest {
        val logger = RecordingLogger()
        val api = Api()

        ProductCatalogSync(api, seededDb(), logger).sync(SyncTrigger.MANUAL)

        assertTrue("${logger.entries.size} log lines for ${api.calls.get()} pages", logger.entries.size <= api.calls.get() * 2 + 6)
        assertTrue("no completion log with the product count", logger.entries.any { it.message.contains(total.toString()) })
    }

    @Test
    fun soft_failure_is_logged_without_duplicates() = runTest {
        val logger = RecordingLogger()

        ProductCatalogSync(Api(failOnPage = 3), seededDb(), logger).sync(SyncTrigger.MANUAL)

        // One API_CHECK entry from safeApiCall plus at most one sync outcome entry.
        val failures = logger.entries.filter { it.level == 'E' || it.level == 'W' }
        assertTrue(failures.toString(), failures.size in 1..2)
    }
}
