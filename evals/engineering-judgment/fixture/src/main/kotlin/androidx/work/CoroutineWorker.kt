package androidx.work

// JVM stand-in for WorkManager's CoroutineWorker and ListenableWorker.Result.
abstract class CoroutineWorker {
    abstract suspend fun doWork(): Result

    sealed interface Result {
        object Success : Result
        object Retry : Result
        object Failure : Result

        companion object {
            fun success(): Result = Success
            fun retry(): Result = Retry
            fun failure(): Result = Failure
        }
    }
}
