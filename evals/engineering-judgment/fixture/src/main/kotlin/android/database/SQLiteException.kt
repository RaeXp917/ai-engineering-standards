package android.database

// JVM stand-in for android.database.sqlite.SQLiteException.
open class SQLiteException(message: String) : RuntimeException(message)
