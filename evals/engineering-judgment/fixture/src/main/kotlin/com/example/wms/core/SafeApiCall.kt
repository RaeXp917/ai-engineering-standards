package com.example.wms.core

import com.example.wms.data.remote.MalformedResponseException
import kotlinx.coroutines.CancellationException
import retrofit2.HttpException
import java.io.IOException
import java.net.SocketTimeoutException
import kotlin.time.TimeSource

/**
 * Runs one remote call and maps its expected failures to [AppResult.Failure].
 * This is the single place where API failures are logged; callers must not log them again.
 */
suspend fun <T> safeApiCall(logger: AppLogger, operation: String, block: suspend () -> T): AppResult<T> {
    val started = TimeSource.Monotonic.markNow()
    return try {
        AppResult.Success(block())
    } catch (e: CancellationException) {
        throw e
    } catch (e: SocketTimeoutException) {
        failure(logger, operation, started, AppError.Timeout, e)
    } catch (e: IOException) {
        failure(logger, operation, started, AppError.NoConnection, e)
    } catch (e: HttpException) {
        failure(logger, operation, started, AppError.Http(e.code), e)
    } catch (e: MalformedResponseException) {
        failure(logger, operation, started, AppError.InvalidResponse, e)
    }
}

private fun failure(
    logger: AppLogger,
    operation: String,
    started: TimeSource.Monotonic.ValueTimeMark,
    error: AppError,
    cause: Throwable,
): AppResult.Failure {
    logger.e(
        LogTags.API,
        "$operation | ERROR | error=$error | retryable=${error.retryable} | durationMs=${started.elapsedNow().inWholeMilliseconds}",
        cause,
    )
    return AppResult.Failure(error)
}
