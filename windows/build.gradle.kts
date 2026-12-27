import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins { id("org.jetbrains.kotlin.jvm") }

java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }

dependencies {
    implementation(project(":core"))
    implementation("org.json:json:20250517")
    testImplementation("junit:junit:4.13.2")
}

tasks.test { testLogging { events("failed"); exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL } }

tasks.jar { archiveFileName.set("hta-alarms.jar"); manifest { attributes("Main-Class" to "io.github.gvd1024.htaalarms.desktop.MainKt") } }

/** build/dist/lib = everything jpackage needs (.github/workflows/hta-alarms-windows.yml). */
tasks.register<Sync>("dist") { from(tasks.jar, configurations.runtimeClasspath); into(layout.buildDirectory.dir("dist/lib")) }
