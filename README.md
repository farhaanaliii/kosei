<div align="center">

# kosei

[![Version](https://img.shields.io/github/v/tag/farhaanaliii/kosei?label=version)](https://github.com/farhaanaliii/kosei/tags)
[![Python Version](https://img.shields.io/badge/python-3.7%2B-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Android%20%7C%20Termux-orange.svg)](https://termux.dev)

Compiles, packages, and signs Android APKs directly on Android devices via Termux. No host machine, Android Studio, or desktop SDK installation required.

</div>

## Build Pipeline

```text
aapt2 compile     ->  compile res/ into .flat files
aapt2 link        ->  link .flat + AndroidManifest.xml -> .apk + R.java
ecj.jar (3.27.0)  ->  compile .java + R.java -> .class files (Java 16)
d8.dex            ->  desugar and convert .class -> classes.dex
zipfile           ->  inject classes.dex into the .apk
zipalign          ->  align uncompressed zip entries (4B / 16KB page alignment)
apksigner.dex     ->  sign the .apk with debug.pk8 and debug.x509.pem
```

## Requirements

- Python >= 3.7
- Termux with `aapt2` and `zipalign` in `$PATH` (`pkg install aapt2 aapt`)
- Runtime toolchain in `~/.kosei/toolchain/` (installed via `kosei setup`)

## Installation

Create a virtual environment and install in editable mode using `uv`:

```bash
uv venv
uv pip install -e .
kosei setup
```

## Usage

Create a project with default package (com.example.hello):

```bash
kosei new Hello
```

Create a project with custom package and directory:

```bash
kosei new Hello -p com.mycompany.hello -d ./projects
```

Build project in current directory:

```bash
kosei build
```

Build project in specified directory:

```bash
kosei build ./projects/Hello
```

Build a release APK signed with your own keystore (see Project Config):

```bash
kosei build --release
```

Clean build artifacts:

```bash
kosei clean ./projects/Hello
```

Download or repair runtime toolchain:

```bash
kosei setup
```

Force re-download complete toolchain:

```bash
kosei setup -f
```

Alternative Python module execution:

```bash
python -m kosei setup
python -m kosei new Hello
python -m kosei build
```

## Project Config

`kosei new` creates `kosei.ini` in the project root with a `[build]` section. That is all it creates. Signing config is yours to add when you do a release build.

App name, package, version and SDK levels are not config. They stay in the manifest and `strings.xml`, where they already live. Delete `kosei.ini` and the defaults below apply anyway. Unknown sections or keys fail the build before anything compiles, so a typo cannot silently change what you ship.

### Build

```ini
[build]
java_version = 16
heap = 256m
output_dir = .
```

- `java_version` is the Java source level passed to ecj.
- `heap` is the `-Xmx` limit for ecj and D8. Raise it if dexing runs out of memory on a bigger project.
- `output_dir` is where the signed APK lands, relative to the project root. `.` is the project root itself.

### Release Signing

Add a `[signing]` section to `kosei.ini`:

```ini
[build]
java_version = 16
heap = 256m
output_dir = .

[signing]
keystore = release.p12
alias = mykey
keystore_password_env = KOSEI_RELEASE_PASSWORD
key_password_env = KOSEI_RELEASE_PASSWORD
```

`keystore` is a path relative to the project root, `alias` is the key inside it. The two `*_password_env` values are environment variable **names**, not passwords. The ini never holds a secret.

The keystore must be PKCS12. Android has no JKS provider, so apksigner under dalvikvm cannot load JKS keystores at all. kosei checks the file before building and rejects JKS with a conversion hint instead of a stack trace. Generate a PKCS12 keystore with:

```bash
keytool -genkeypair -keystore release.p12 -storetype PKCS12 -alias mykey -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Your Name" -storepass your-password -keypass your-password
```

Then export the password and build:

```bash
export KOSEI_RELEASE_PASSWORD=your-password
kosei build --release
```

If the variable is not set, kosei asks with a masked prompt before building starts. Both password keys pointing at the same variable means one prompt and one password for keystore and key. Point them at different variables if your key password differs. Either way the password reaches apksigner through its child process environment, never the command line.

`[signing]` is read only for `--release`. A normal build always uses the bundled debug key, config or not.

### Release Example

Create the project and generate a keystore in its root:

```bash
kosei new Hello
cd Hello
keytool -genkeypair -keystore release.p12 -storetype PKCS12 -alias mykey -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Your Name" -storepass your-password -keypass your-password
```

Add the `[signing]` section to `kosei.ini`, below the `[build]` section that `kosei new` created:

```ini
[signing]
keystore = release.p12
alias = mykey
keystore_password_env = KOSEI_RELEASE_PASSWORD
key_password_env = KOSEI_RELEASE_PASSWORD
```

Export the keystore password and build:

```bash
export KOSEI_RELEASE_PASSWORD=your-password
kosei build --release
```

This produces `Hello_v1.0_release.apk` in the project root, signed with `release.p12`.

### Debug vs Release

|  | Debug | Release |
|---|---|---|
| Signing | Bundled debug key | Your PKCS12 keystore |
| Resources | aapt2 `--debug-mode`, app is debuggable | No debug mode |
| Dex | D8 `--debug`, debug info kept | D8 `--release`, debug info stripped |
| Intermediates | `build/debug/` | `build/release/` |
| Output | `[AppName]_v[Version].apk` | `[AppName]_v[Version]_release.apk` |

Intermediates and caches are separate per mode, like Gradle variants. Switching modes never reuses the other mode's dex, and `kosei clean` removes both.

A manifest that explicitly sets `android:debuggable="true"` refuses a release build. Remove it or set it to `false` and let the build mode decide.

## Toolchain Binaries

All runtime binaries execute natively on Android's `dalvikvm` engine and are managed via `kosei setup` from [kosei-toolchain](https://github.com/farhaanaliii/kosei-toolchain).

| File | Description | Purpose |
|---|---|---|
| `android.jar` | Android framework resource stubs | Passed to `aapt2 link -I` to resolve `@android:` attribute references and generate `R.java` |
| `android.classes.jar` | Android framework class definitions | Passed to `ecj.jar` via `-cp` so the Java compiler resolves `android.*` imports |
| `ecj.jar` | Eclipse Java Compiler 3.27.0 (patched for Dalvik) | Invoked via `dalvikvm -cp ecj.jar org.eclipse.jdt.internal.compiler.batch.Main` to compile Java source into `.class` files (up to Java 16) |
| `d8.dex` | Google D8 Dexer packaged as `.dex` | Invoked via `dalvikvm -cp d8.dex com.android.tools.r8.D8` to desugar and convert `.class` bytecode into `classes.dex` |
| `apksigner.dex` | Android APK Signer tool packaged as `.dex` | Invoked via `dalvikvm -cp apksigner.dex com.android.apksigner.ApkSignerTool` to apply v1, v2, and v3 signatures |
| `debug.pk8` | PKCS8 private key for debug signing | Provided to `apksigner` via `--key` to sign debug builds |
| `debug.x509.pem` | X.509 certificate for debug signing | Provided to `apksigner` via `--cert` alongside `debug.pk8` |

## Technical Roadmap

- [x] **Native ART Engine Execution**: Execute compilation toolchain (`ecj`, `d8`, `apksigner`) natively on Dalvik VM without host JDK dependencies.
- [x] **Java 16 & Google D8 Support**: Modernized compilation pipeline with ECJ 3.27.0 and Google D8 dexer replacing legacy dx.
- [x] **Jar & Native Binary Bundling**: Automated linking for 3rd-party `.jar` files in `app/libs/` and `.so` binaries in `app/src/main/jniLibs/`.
- [x] **Automatic Multidex Support**: DEX splitting and secondary dex injection for large codebases exceeding 64k method limits.
- [x] **Release Keystore Signing**: `kosei build --release` signs with the keystore from `kosei.ini`, passwords via environment variables or masked prompt.
- [x] **Incremental Compilation Engine**: Hashing system to cache resource compilation and Java bytecode, rebuilding only modified sources.
- [x] **Zipalign Optimization Engine**: Native 4-byte and 16-byte memory page boundary alignment for uncompressed zip entries prior to signature verification.
- [ ] **Kotlin Compiler Support**: Integration of `kotlinc` targeting Dalvik/ART bytecode for `.kt` source files.
- [ ] **AAR & Remote Dependency Resolution**: Parsing `.aar` archives and automated transitive Maven package resolution.
- [ ] **Automated ADB Deployment**: Device deployment via `--install` and `--launch` options using local ADB service.

## Maintainer

Created and maintained by [Farhan Ali](https://github.com/farhaanaliii) (i.farhanali.dev@gmail.com).


