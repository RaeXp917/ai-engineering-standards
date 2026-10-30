package com.example.wms.ui.theme

import androidx.compose.ColorScheme
import androidx.compose.MaterialTheme
import androidx.compose.ui.graphics.Color

// The only place where color literals live.
private val Blue700 = Color(0xFF1565C0)
private val Amber600 = Color(0xFFFFB300)
private val Red700 = Color(0xFFD32F2F)
private val Grey900 = Color(0xFF212121)

val LightColors = ColorScheme(
    primary = Blue700,
    onPrimary = Color.White,
    secondary = Amber600,
    onSecondary = Grey900,
    error = Red700,
    onError = Color.White,
    surface = Color.White,
    onSurface = Grey900,
)

fun WmsTheme(content: () -> Unit) {
    MaterialTheme.colorScheme = LightColors
    content()
}
