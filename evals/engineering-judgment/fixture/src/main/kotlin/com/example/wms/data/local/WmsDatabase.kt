package com.example.wms.data.local

import android.database.SQLiteException
import androidx.room.RoomDatabase
import androidx.room.Table
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

data class ProductEntity(
    val id: String,
    val sku: String,
    val name: String,
    val priceCents: Long,
    val currency: String,
)

data class DocumentEntity(val id: String, val number: String)

data class DocumentLineEntity(
    val id: String,
    val documentId: String,
    val productId: String,
    val quantity: Int,
)

class WmsDatabase : RoomDatabase() {
    val products = Table<String, ProductEntity>(this) { it.id }
    val documents = Table<String, DocumentEntity>(this) { it.id }
    val documentLines = Table<String, DocumentLineEntity>(this) { it.id }

    val productDao = ProductDao(this)
    val documentDao = DocumentDao(this)
}

/** Room-style DAO. Each method is one statement; group them with [WmsDatabase.withTransaction]. */
class ProductDao(private val db: WmsDatabase) {
    fun observeAll(): Flow<List<ProductEntity>> = db.products.all.map { it.values.sortedBy(ProductEntity::name) }
    fun observeById(id: String): Flow<ProductEntity?> = db.products.all.map { it[id] }
    suspend fun getAllIds(): Set<String> = db.products.current().keys

    @Throws(SQLiteException::class)
    suspend fun upsert(product: ProductEntity) = db.products.upsert(product)

    @Throws(SQLiteException::class)
    suspend fun upsertAll(products: List<ProductEntity>) = products.forEach(db.products::upsert)

    suspend fun deleteByIds(ids: Collection<String>) = ids.forEach(db.products::delete)
}

class DocumentDao(private val db: WmsDatabase) {
    suspend fun getDocument(id: String): DocumentEntity? = db.documents.current()[id]
    suspend fun getLines(documentId: String): List<DocumentLineEntity> =
        db.documentLines.current().values.filter { it.documentId == documentId }.sortedBy(DocumentLineEntity::id)

    @Throws(SQLiteException::class)
    suspend fun updateLine(line: DocumentLineEntity) = db.documentLines.upsert(line)
}
