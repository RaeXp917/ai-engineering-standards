package androidx.lifecycle

import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel

/** Dispatcher used by [ViewModel.viewModelScope]; tests replace it (Android uses Dispatchers.Main.immediate). */
object ViewModelDispatchers {
    var main: CoroutineDispatcher = Dispatchers.Unconfined
}

// JVM stand-in for the AndroidX ViewModel and its viewModelScope.
abstract class ViewModel {
    val viewModelScope: CoroutineScope = CoroutineScope(SupervisorJob() + ViewModelDispatchers.main)

    protected open fun onCleared() {}

    /** Called by the framework when the screen is finished. */
    fun clear() {
        viewModelScope.cancel()
        onCleared()
    }
}
