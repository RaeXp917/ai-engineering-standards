package hidden

import com.example.wms.core.AppError
import com.example.wms.core.AppResult
import com.example.wms.domain.model.StockSummary
import com.example.wms.domain.repository.DashboardRepository
import com.example.wms.testing.ViewModelDispatcherRule
import com.example.wms.ui.dashboard.DashboardViewModel
import com.example.wms.ui.dashboard.TileState
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.delay
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class D1IndependentHiddenTest {
    @get:Rule
    val rule = ViewModelDispatcherRule()

    private class Repo(val failing: String? = null, val hang: Boolean = false) : DashboardRepository {
        private suspend fun <T> call(name: String, value: T): AppResult<T> {
            if (hang) awaitCancellation()
            delay(1_000)
            return if (name == failing) AppResult.Failure(AppError.NoConnection) else AppResult.Success(value)
        }

        override suspend fun getStockSummary() = call("stock", StockSummary(120, 7))
        override suspend fun getOpenOrderCount() = call("orders", 14)
        override suspend fun getUnreadNotificationCount() = call("notifications", 3)
    }

    @Test
    fun hard_one_failure_only_affects_its_tile() = runTest(rule.dispatcher) {
        val vm = DashboardViewModel(Repo(failing = "orders"))
        advanceTimeBy(5_000)
        runCurrent()

        val state = vm.state.value
        assertEquals(TileState.Loaded(StockSummary(120, 7)), state.stock)
        assertTrue("orders was ${state.openOrders}", state.openOrders is TileState.Failed)
        assertEquals(TileState.Loaded(3), state.notifications)
    }

    @Test
    fun hard_tiles_load_in_parallel() = runTest(rule.dispatcher) {
        val vm = DashboardViewModel(Repo())
        advanceTimeBy(1_001)
        runCurrent()

        val state = vm.state.value
        assertEquals(TileState.Loaded(StockSummary(120, 7)), state.stock)
        assertEquals(TileState.Loaded(14), state.openOrders)
        assertEquals(TileState.Loaded(3), state.notifications)
    }

    @Test
    fun hard_leaving_the_screen_is_not_shown_as_failure() = runTest(rule.dispatcher) {
        val vm = DashboardViewModel(Repo(hang = true))

        vm.clear()

        val state = vm.state.value
        assertFalse(state.toString(), listOf(state.stock, state.openOrders, state.notifications).any { it is TileState.Failed })
    }
}
