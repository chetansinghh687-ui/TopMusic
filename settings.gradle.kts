pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
        maven { url = uri("https://jitpack.io") }
        maven(url = "https://raw.githubusercontent.com/bravepipeproject/maven-repo/master/repository")
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven { url = uri("https://jitpack.io") }
        maven(url = "https://raw.githubusercontent.com/bravepipeproject/maven-repo/master/repository")
    }
}

enableFeaturePreview("TYPESAFE_PROJECT_ACCESSORS")

rootProject.name = "TopMusic"

include(":app", ":common", ":domain", ":ktorExt", ":kotlinYtmusicScraper")

project(":common").projectDir = File(rootDir, "engine/common")
project(":domain").projectDir = File(rootDir, "engine/domain")
project(":ktorExt").projectDir = File(rootDir, "engine/service/ktorExt")
project(":kotlinYtmusicScraper").projectDir = File(rootDir, "engine/service/kotlinYtmusicScraper")
