package com.example.wms.core

import androidx.annotation.StringRes

/** User-facing text that the UI resolves with stringResource. Keeps Context out of ViewModels. */
data class UiText(@StringRes val id: Int, val args: List<Any> = emptyList())
