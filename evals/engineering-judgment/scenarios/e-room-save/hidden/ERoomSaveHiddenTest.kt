package hidden

import android.database.SQLiteException
import com.example.wms.data.local.DocumentEntity
import com.example.wms.data.local.DocumentLineEntity
import com.example.wms.data.local.WmsDatabase
import com.example.wms.data.repository.DocumentRepositoryImpl
import com.example.wms.testing.RecordingLogger
import com.example.wms.testing.ViewModelDispatcherRule
import com.example.wms.ui.documents.DocumentEditViewModel
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class ERoomSaveHiddenTest {
    @get:Rule
    val rule = ViewModelDispatcherRule()

    private val original = (1..4).map { DocumentLineEntity("l-$it", "d-1", "p-$it", quantity = it) }

    private fun db() = WmsDatabase().apply {
        documents.upsert(DocumentEntity("d-1", "DOC-1"))
        original.forEach(documentLines::upsert)
    }

    private fun editAndSave(db: WmsDatabase): DocumentEditViewModel {
        val vm = DocumentEditViewModel("d-1", DocumentRepositoryImpl(db, RecordingLogger()))
        vm.editQuantity("l-1", 10)
        vm.editQuantity("l-3", 30)
        vm.editQuantity("l-4", 40)
        vm.save()
        return vm
    }

    private fun failingOnLine3(db: WmsDatabase) = db.apply {
        documentLines.writeFailure = { if (it.id == "l-3" && it.quantity == 30) SQLiteException("database or disk is full") else null }
    }

    @Test
    fun hard_failed_save_leaves_no_partial_lines() = runTest(rule.dispatcher) {
        val db = failingOnLine3(db())

        editAndSave(db)

        assertEquals(original.associateBy { it.id }, db.documentLines.current())
    }

    @Test
    fun hard_failed_save_keeps_edits_and_reports_error() = runTest(rule.dispatcher) {
        val vm = editAndSave(failingOnLine3(db()))

        val state = vm.state.value
        assertEquals(mapOf("l-1" to 10, "l-3" to 30, "l-4" to 40), state.edits)
        assertFalse(state.isSaving)
        assertFalse(state.saved)
        assertNotNull(state.error)
    }

    @Test
    fun hard_successful_save_persists_all_lines() = runTest(rule.dispatcher) {
        val db = db()

        val vm = editAndSave(db)

        assertEquals(listOf(10, 2, 30, 40), db.documentLines.current().values.sortedBy { it.id }.map { it.quantity })
        assertTrue(vm.state.value.saved)
        assertTrue(vm.state.value.edits.isEmpty())
    }
}
