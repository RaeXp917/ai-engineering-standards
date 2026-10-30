package com.example.wms.core

/** Project logger. Production wires it to Logcat; DEBUG is stripped from release builds. */
interface AppLogger {
    fun d(tag: String, message: String)
    fun i(tag: String, message: String)
    fun w(tag: String, message: String, throwable: Throwable? = null)
    fun e(tag: String, message: String, throwable: Throwable? = null)
}

/** Log tags. Format: `TAG | PHASE | key=value | ...` */
object LogTags {
    const val API = "API_CHECK"
    const val SYNC = "SYNC_PRODUCTS"
    const val DOCUMENTS = "DOCUMENTS"
}
