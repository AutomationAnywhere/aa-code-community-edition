# Where the package SDK comes from

This folder holds two starter projects for building **custom Automation Anywhere packages**, as text only:

| Folder | What it is |
|---|---|
| `template/` | The minimal starter that `scripts/new_package.py` copies (Connect, Disconnect, one `GetItems` action, a test). |
| `sample-twilio/` | A complete 44-action package to read for patterns. |

**No Automation Anywhere binaries are shipped.** The compile-time and runtime SDK jars
(`package-compileonly-sdk-1.7.0.jar`, `package-runtime-sdk-1.0.0.jar`), the Gradle 7.6.2 wrapper (`gradle-wrapper.jar`, `gradlew`, `gradlew.bat`),
Automation Anywhere's sample actions and the javadoc all come from Automation Anywhere's own download, fetched on demand by
`scripts/package_sdk.py`:

| Download | Pinned SHA-256 |
|---|---|
| `A360-package-sdk-2.13.0.zip` (<https://aai.widen.net/content/l73qmay0p3/original/A360-package-sdk-2.13.0.zip>) | `b3c381a137a2ce5cb73f50682921c58bf39477f812817b4ca9644e493d0094e0` |
| `A360-package-sdk-2.13.0-javadoc.zip` (<https://aai.widen.net/content/5zopldbex3/original/A360-package-sdk-2.13.0-javadoc.zip>) | `5bbcf8c6a0151b1b7a3aeb8e7473ba37540ec714cb205c1df6e2ba57f06c8d63` |

Both links are the ones on <https://docs.automationanywhere.com/r/automation-360/cloud-create-package-overview>. After
unpacking, each jar and wrapper script is checked again against its own pinned SHA-256 in `scripts/package_sdk.py`. The Gradle wrapper jar
inside the zip equals the checksum Gradle publishes for 7.6.2
(`https://services.gradle.org/distributions/gradle-7.6.2-wrapper.jar.sha256`). The jars inside the 2.13.0 zip are
byte-for-byte the files earlier versions of this plugin bundled.

The compile-time SDK jar is a shaded build that also bundles third-party libraries (for example Jackson, Guava, Bouncy
Castle). It is used as `compileOnly`, so it is not shipped inside the packages built from it.

To move to a newer SDK, change `SDK_VERSION`, the URLs and the hashes in `scripts/package_sdk.py` (`shasum -a 256` on the
new zips) and the table above.

The SDK is Automation Anywhere's, under its own terms, and is not covered by the repository's `LICENSE`.
