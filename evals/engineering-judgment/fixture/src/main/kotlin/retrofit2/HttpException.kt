package retrofit2

// JVM stand-in for retrofit2.HttpException.
class HttpException(val code: Int) : RuntimeException("HTTP $code") {
    fun code(): Int = code
}
