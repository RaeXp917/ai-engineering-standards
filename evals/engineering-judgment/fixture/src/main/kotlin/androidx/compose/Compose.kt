// JVM stand-ins for the small part of Jetpack Compose this fixture uses.
// They only need to compile; they do not render anything.
@file:Suppress("UNUSED_PARAMETER", "FunctionName")

package androidx.compose

import androidx.compose.ui.graphics.Color

annotation class Composable

fun Column(content: () -> Unit) = content()
fun Row(content: () -> Unit) = content()
fun Text(text: String, color: Color = Color.Unspecified) {}
fun CircularProgressIndicator() {}
fun Button(onClick: () -> Unit, enabled: Boolean = true, colors: ButtonColors = ButtonDefaults.buttonColors(), content: () -> Unit) = content()

data class ButtonColors(val containerColor: Color, val contentColor: Color)

object ButtonDefaults {
    fun buttonColors(
        containerColor: Color = MaterialTheme.colorScheme.primary,
        contentColor: Color = MaterialTheme.colorScheme.onPrimary,
    ) = ButtonColors(containerColor, contentColor)
}

data class ColorScheme(
    val primary: Color,
    val onPrimary: Color,
    val secondary: Color,
    val onSecondary: Color,
    val error: Color,
    val onError: Color,
    val surface: Color,
    val onSurface: Color,
)

object MaterialTheme {
    var colorScheme: ColorScheme = ColorScheme(
        Color.Unspecified, Color.Unspecified, Color.Unspecified, Color.Unspecified,
        Color.Unspecified, Color.Unspecified, Color.Unspecified, Color.Unspecified,
    )
}

/** Resolves a string resource. The fixture returns a placeholder instead of the text. */
fun stringResource(id: Int, vararg formatArgs: Any): String = "@string/$id"
