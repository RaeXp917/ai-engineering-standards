package com.example.wms.testing

import androidx.lifecycle.ViewModelDispatchers
import com.example.wms.core.AppLogger
import kotlinx.coroutines.test.TestDispatcher
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import org.junit.rules.TestWatcher
import org.junit.runner.Description

/** Records log calls so tests can assert behaviour without depending on exact text. */
class RecordingLogger : AppLogger {
    data class Entry(val level: Char, val tag: String, val message: String, val throwable: Throwable?)

    val entries = mutableListOf<Entry>()

    override fun d(tag: String, message: String) { entries += Entry('D', tag, message, null) }
    override fun i(tag: String, message: String) { entries += Entry('I', tag, message, null) }
    override fun w(tag: String, message: String, throwable: Throwable?) { entries += Entry('W', tag, message, throwable) }
    override fun e(tag: String, message: String, throwable: Throwable?) { entries += Entry('E', tag, message, throwable) }
}

/** Runs viewModelScope on a test dispatcher (Android: MainDispatcherRule). */
class ViewModelDispatcherRule(val dispatcher: TestDispatcher = UnconfinedTestDispatcher()) : TestWatcher() {
    override fun starting(description: Description) {
        ViewModelDispatchers.main = dispatcher
    }
}
