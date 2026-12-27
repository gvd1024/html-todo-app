// HTA Alarms for Windows (R3-7): a small desktop app on the same `core` as the Android app (../android/core).
pluginManagement {
    repositories { mavenCentral(); gradlePluginPortal() }
    plugins { id("org.jetbrains.kotlin.jvm") version "2.4.21" }
}
dependencyResolutionManagement { repositories { mavenCentral() } }
rootProject.name = "hta-alarms-windows"
include(":core")
project(":core").projectDir = file("../android/core")
