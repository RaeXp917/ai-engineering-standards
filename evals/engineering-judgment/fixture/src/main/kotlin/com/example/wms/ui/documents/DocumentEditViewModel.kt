package com.example.wms.ui.documents

import androidx.lifecycle.ViewModel
import com.example.wms.core.UiText
import com.example.wms.domain.model.DocumentLine
import com.example.wms.domain.repository.DocumentRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class DocumentEditState(
    val lines: List<DocumentLine> = emptyList(),
    /** Unsaved quantity edits by line id. */
    val edits: Map<String, Int> = emptyMap(),
    val isSaving: Boolean = false,
    val saved: Boolean = false,
    val error: UiText? = null,
)

class DocumentEditViewModel(
    private val documentId: String,
    private val repository: DocumentRepository,
) : ViewModel() {
    private val _state = MutableStateFlow(DocumentEditState())
    val state: StateFlow<DocumentEditState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            val document = repository.getDocument(documentId) ?: return@launch
            _state.update { it.copy(lines = document.lines) }
        }
    }

    fun editQuantity(lineId: String, quantity: Int) {
        _state.update { it.copy(edits = it.edits + (lineId to quantity), saved = false) }
    }

    fun save() {
        val current = _state.value
        if (current.isSaving || current.edits.isEmpty()) return
        val updated = current.lines.map { line -> current.edits[line.id]?.let { line.copy(quantity = it) } ?: line }
        viewModelScope.launch {
            _state.update { it.copy(isSaving = true, error = null) }
            repository.saveLines(documentId, updated)
            _state.update { it.copy(lines = updated, edits = emptyMap(), isSaving = false, saved = true) }
        }
    }
}
