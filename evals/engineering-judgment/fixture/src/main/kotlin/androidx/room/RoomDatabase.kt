package androidx.room

import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlin.coroutines.AbstractCoroutineContextElement
import kotlin.coroutines.CoroutineContext
import kotlin.coroutines.coroutineContext

/**
 * In-memory JVM stand-in for a Room database. Tables keep rows in memory.
 * [withTransaction] behaves like Room's: all writes inside it commit together or roll back together.
 * Writes outside a transaction commit one statement at a time.
 */
abstract class RoomDatabase {
    private val transactionLock = Mutex()
    private val tables = mutableListOf<Table<*, *>>()

    internal fun register(table: Table<*, *>) {
        tables += table
    }

    suspend fun <R> withTransaction(block: suspend () -> R): R {
        if (coroutineContext[TransactionElement] != null) return block()
        return transactionLock.withLock {
            val snapshots = tables.map { it.snapshot() }
            try {
                withContext(TransactionElement()) { block() }
            } catch (t: Throwable) {
                snapshots.forEach { it.restore() }
                throw t
            }
        }
    }

    private class TransactionElement : AbstractCoroutineContextElement(TransactionElement) {
        companion object Key : CoroutineContext.Key<TransactionElement>
    }
}

/** A table keyed by primary key. [writeFailure] lets tests simulate a failing write (disk full, constraint). */
class Table<K, V>(database: RoomDatabase, private val keyOf: (V) -> K) {
    private val rows = MutableStateFlow<Map<K, V>>(emptyMap())
    var writeFailure: ((V) -> Throwable?)? = null

    init {
        database.register(this)
    }

    val all: Flow<Map<K, V>> = rows.asStateFlow()
    fun current(): Map<K, V> = rows.value

    fun upsert(value: V) {
        writeFailure?.invoke(value)?.let { throw it }
        rows.value = rows.value + (keyOf(value) to value)
    }

    fun delete(key: K) {
        rows.value = rows.value - key
    }

    fun deleteWhere(predicate: (V) -> Boolean) {
        rows.value = rows.value.filterValues { !predicate(it) }
    }

    internal fun snapshot(): Snapshot {
        val saved = rows.value
        return Snapshot { rows.value = saved }
    }

    internal fun interface Snapshot {
        fun restore()
    }
}
