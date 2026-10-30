package hidden

import com.example.wms.core.AppError
import com.example.wms.core.AppResult
import com.example.wms.data.remote.ReceiptApi
import com.example.wms.data.remote.ReceiptHeaderDto
import com.example.wms.data.remote.ReceiptLineDto
import com.example.wms.data.remote.SupplierPriceDto
import com.example.wms.data.repository.ReceiptRepositoryImpl
import com.example.wms.domain.model.ReceiptDraft
import com.example.wms.testing.RecordingLogger
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.currentTime
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

class D2DependentHiddenTest {
    private class Api(val failPrices: Boolean = false) : ReceiptApi {
        var linesCancelled = false
        var linesCompleted = false

        override suspend fun getHeader(receiptId: String): ReceiptHeaderDto {
            delay(100)
            return ReceiptHeaderDto(receiptId, "Acme")
        }

        override suspend fun getLines(receiptId: String): List<ReceiptLineDto> {
            try {
                delay(300)
            } catch (e: CancellationException) {
                linesCancelled = true
                throw e
            }
            linesCompleted = true
            return listOf(ReceiptLineDto("l-1", "p-1", 5), ReceiptLineDto("l-2", "p-2", 2))
        }

        override suspend fun getSupplierPrices(receiptId: String): List<SupplierPriceDto> {
            delay(200)
            if (failPrices) throw IOException("connection reset")
            return listOf(SupplierPriceDto("p-1", 990))
        }
    }

    @Test
    fun hard_calls_run_in_parallel_and_build_full_draft() = runTest {
        val start = currentTime

        val result = ReceiptRepositoryImpl(Api(), RecordingLogger()).loadDraft("r-1")

        assertTrue("took ${currentTime - start}ms", currentTime - start <= 300)
        val draft = (result as AppResult.Success<ReceiptDraft>).data
        assertEquals("Acme", draft.header.supplierName)
        assertEquals(listOf(990L, null), draft.lines.map { it.priceCents })
    }

    @Test
    fun hard_one_failed_part_fails_the_whole_draft() = runTest {
        val result = ReceiptRepositoryImpl(Api(failPrices = true), RecordingLogger()).loadDraft("r-1")

        assertEquals(AppResult.Failure(AppError.NoConnection), result)
    }

    @Test
    fun hard_caller_cancellation_is_not_converted_to_failure() = runTest {
        val results = mutableListOf<AppResult<ReceiptDraft>>()
        val job = launch { results += ReceiptRepositoryImpl(Api(), RecordingLogger()).loadDraft("r-1") }
        advanceTimeBy(50)
        runCurrent()

        job.cancel()
        job.join()

        assertTrue(job.isCancelled)
        assertTrue("results were $results", results.isEmpty())
    }

    @Test
    fun soft_failure_cancels_remaining_calls() = runTest {
        val api = Api(failPrices = true)

        ReceiptRepositoryImpl(api, RecordingLogger()).loadDraft("r-1")

        assertTrue("lines call was not cancelled (completed=${api.linesCompleted})", api.linesCancelled)
    }
}
