package com.example.wms.core

/** Result type used across layers. Data sources map framework exceptions into [AppError]. */
sealed interface AppResult<out T> {
    data class Success<T>(val data: T) : AppResult<T>
    data class Failure(val error: AppError) : AppResult<Nothing>
}

sealed interface AppError {
    val retryable: Boolean

    data object Timeout : AppError {
        override val retryable = true
    }

    data object NoConnection : AppError {
        override val retryable = true
    }

    data class Http(val code: Int) : AppError {
        override val retryable get() = code == 429 || code >= 500
    }

    /** The backend answered, but the payload broke the API contract. */
    data object InvalidResponse : AppError {
        override val retryable = false
    }

    /** A local database write or read failed. */
    data object Storage : AppError {
        override val retryable = false
    }
}
