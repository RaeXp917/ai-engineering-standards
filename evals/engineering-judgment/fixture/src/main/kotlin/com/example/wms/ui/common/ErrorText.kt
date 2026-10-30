package com.example.wms.ui.common

import com.example.wms.R
import com.example.wms.core.AppError
import com.example.wms.core.UiText

/** Maps a failure to the message shown to the user. */
fun AppError.toUiText(): UiText = when (this) {
    AppError.Timeout -> UiText(R.string.error_timeout)
    AppError.NoConnection -> UiText(R.string.error_no_connection)
    is AppError.Http -> UiText(R.string.error_server)
    AppError.InvalidResponse -> UiText(R.string.error_invalid_response)
    AppError.Storage -> UiText(R.string.error_storage)
}
