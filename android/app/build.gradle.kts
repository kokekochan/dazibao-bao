plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// A release without an upload key must remain unsigned. Only debug uses the
// development key. A partial key configuration should never pass silently.
val keystorePath = System.getenv("DAZIBAO_KEYSTORE")?.takeIf { it.isNotBlank() }
val keystorePassword = System.getenv("DAZIBAO_KEYSTORE_PASSWORD")?.takeIf { it.isNotEmpty() }
require((keystorePath == null) == (keystorePassword == null)) {
    "Supply both DAZIBAO_KEYSTORE and DAZIBAO_KEYSTORE_PASSWORD, or neither"
}

android {
    namespace = "app.dazibao"
    compileSdk = 36

    defaultConfig {
        applicationId = "app.dazibao"
        minSdk = 26
        targetSdk = 36
        versionCode = 3
        versionName = "1.0.2"
        manifestPlaceholders["appLabel"] = "Dazibao"
    }

    signingConfigs {
        if (keystorePath != null && keystorePassword != null) {
            create("release") {
                storeFile = file(keystorePath)
                storePassword = keystorePassword
                storeType = "pkcs12"
                keyAlias = System.getenv("DAZIBAO_KEY_ALIAS") ?: "dazibao"
                keyPassword = keystorePassword
            }
        }
    }

    buildTypes {
        debug {
            // Install an internal test without replacing a signed app or its progress.
            applicationIdSuffix = ".internal"
            manifestPlaceholders["appLabel"] = "Dazibao Test"
        }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release")
        }
        create("store") {
            initWith(getByName("release"))
            // Sign the store artifacts offline. Never reuse a CI preview key.
            signingConfig = null
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }

    // The widget and lesson can switch languages while offline.
    bundle { language { enableSplit = false } }

    // Recitations are played straight from the APK, so keep them uncompressed.
    androidResources { noCompress += listOf("m4a", "opus") }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}

// Keep the full course separate from the store assets, even when
// both packages are built in one Gradle invocation. Ignore local recording sessions.
android.sourceSets["main"].assets.setSrcDirs(emptyList<String>())
val prepareInternal by tasks.registering(Exec::class) {
    workingDir(rootDir.parentFile)
    commandLine(System.getenv("PYTHON") ?: "python3", "tools/prepare-internal.py")
}
val lessonAssets by tasks.registering(Sync::class) {
    dependsOn(prepareInternal)
    from("src/main/assets/quotes.json")
    from("../../.cache/internal/book/book.json")
    from("../../.cache/internal/web") { include("lesson/**", "ui.js") }
    from("../../.cache/internal/audio") { include("*.m4a"); into("audio") }
    into(layout.buildDirectory.dir("lessonAssets"))
}
for (variant in listOf("debug", "release")) {
    android.sourceSets[variant].assets.srcDir(layout.buildDirectory.dir("lessonAssets"))
    android.sourceSets[variant].manifest.srcFile("src/internal/AndroidManifest.xml")
}

val prepareStore by tasks.registering(Exec::class) {
    workingDir(rootDir.parentFile)
    commandLine(System.getenv("PYTHON") ?: "python3", "tools/prepare-store.py")
}
val storeAssets by tasks.registering(Sync::class) {
    dependsOn(prepareStore)
    from("src/main/assets/quotes.json")
    from("../../.cache/store/web") { include("lesson/**", "ui.js") }
    from("../../.cache/store/audio") { include("*.m4a"); into("audio") }
    into(layout.buildDirectory.dir("storeAssets"))
}
android.sourceSets["store"].assets.srcDir(layout.buildDirectory.dir("storeAssets"))
tasks.configureEach {
    when (name) {
        "preStoreBuild" -> dependsOn(storeAssets)
        "preDebugBuild", "preReleaseBuild" -> dependsOn(lessonAssets)
    }
}
