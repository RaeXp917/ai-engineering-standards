import org.jetbrains.kotlin.gradle.dsl.KotlinJvmProjectExtension

// The Kotlin plugin goes on the buildscript classpath so the build resolves offline
// from the artifacts Android projects already cache.
buildscript {
    repositories {
        google()
        mavenCentral()
    }
    dependencies {
        classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.2.21")
    }
}

apply(plugin = "org.jetbrains.kotlin.jvm")

repositories {
    google()
    mavenCentral()
}

configure<KotlinJvmProjectExtension> {
    jvmToolchain(17)
}

dependencies {
    "implementation"("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.10.2")
    "testImplementation"("junit:junit:4.13.2")
    "testImplementation"("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.10.2")
}

// Stand-in for AAPT: generates R.string from src/main/res/values/strings.xml.
val generateR by tasks.registering {
    val stringsXml = file("src/main/res/values/strings.xml")
    val outDir = layout.buildDirectory.dir("generated/r")
    inputs.file(stringsXml)
    outputs.dir(outDir)
    doLast {
        val names = Regex("""<string\s+name="([a-z0-9_]+)"""").findAll(stringsXml.readText()).map { it.groupValues[1] }.toList()
        val body = names.mapIndexed { i, n -> "        const val $n = ${0x7f0e0000 + i}" }.joinToString("\n")
        val out = outDir.get().file("com/example/wms/R.kt").asFile
        out.parentFile.mkdirs()
        out.writeText("package com.example.wms\n\nobject R {\n    object string {\n$body\n    }\n}\n")
    }
}

the<KotlinJvmProjectExtension>().sourceSets["main"].kotlin.srcDir(generateR)

tasks.named<Test>("test") {
    testLogging { events("failed") }
}
