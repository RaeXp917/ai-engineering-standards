package androidx.compose.ui.graphics

// JVM stand-in for the Compose Color class.
@JvmInline
value class Color(val value: Long) {
    companion object {
        val Unspecified = Color(0L)
        val Black = Color(0xFF000000)
        val White = Color(0xFFFFFFFF)
        val Red = Color(0xFFFF0000)
        val Green = Color(0xFF00FF00)
    }
}
