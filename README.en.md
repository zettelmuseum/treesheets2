# TreeSheets Android – ARM64

This repository contains the Android-specific adaptation of the official TreeSheets app. It is not a standalone fork of the complete desktop project: the build checks out a pinned version of the official source code and applies reproducible Android, export, XML-import, and Lobster patches.

**Target platform:** Android, `arm64-v8a` (ARM64) only.  
**Upstream base:** [aardappel/treesheets](https://github.com/aardappel/treesheets), commit `a35f9e32b5be5c1c21b64195dd7a5b7c29a0f972`.  
**Public Android document folder:** `/storage/emulated/0/Documents/treesheets`.

> This document describes the source code and build configuration. It does not claim that every feature has already been manually tested in a running APK on every Android device. In particular, PDF typography, XML compatibility with arbitrary files, and Dark Mode rendering should be checked on-device.

## 1. Design and differences from upstream

The build checks out the official upstream source code and applies the Android changes separately from this repository's `scripts/` directory. This keeps the modifications traceable and avoids maintaining a permanently modified copy of the upstream source tree.

The main areas of change are:

- Android filesystem access and document management;
- Android menus and file selection;
- additional text, HTML, PNG, and PDF export paths;
- XML import using the original TreeSheets parser;
- integration of the Lobster runtime into the native TreeSheets core and its Flutter interface;
- optional Dark Theme for on-screen display;
- ARM64-only packaging and a CI build limited to the Android APK.

The original TreeSheets document data and underlying cell/grid model continue to be managed by the TreeSheets core. Where possible, the additional features use its existing export, import, and drawing logic.

## 2. Android target and packaging

### 2.1 ARM64 only

The Android Gradle build sets the NDK ABI filter to `arm64-v8a`. Native libraries for `armeabi-v7a`, `x86`, and `x86_64` are also explicitly excluded from APK packaging. This is necessary because native CMake dependencies could otherwise add additional ABIs to the Flutter APK even when Flutter is invoked with `--target-platform android-arm64`.

The workflow produces only the Android release APK. It does not build desktop, browser, web, or other platform variants.

### 2.2 Android file access permission

The app uses one shared, user-visible folder for its documents. On Android 11 and later, it uses the Android special **“All files access”** permission (`MANAGE_EXTERNAL_STORAGE`). The app checks whether access has been granted and can open the corresponding Android settings page.

This permission is a deliberate technical choice that allows the app to work directly with a normal directory containing many files. File operations may fail if access has not been granted. There is no silent fallback to private app storage.

## 3. Documents and file management

### 3.1 One shared external folder

The fixed folder used by the Android app is:

```text
/storage/emulated/0/Documents/treesheets
```

TreeSheets documents, imported and newly created Lobster scripts, and exported files are stored there. The folder is created when necessary.

This differs from the original Flutter behavior, which uses the general app documents directory through `getApplicationDocumentsDirectory()`. The Android app is designed to avoid scattering working files across multiple, hard-to-find locations.

**Important when upgrading from an older APK:** Files already stored in the private app directory are not migrated automatically. If needed, copy them once to `Documents/treesheets` using a file manager.

### 3.2 Opening .cts documents

The Open interface has been changed so that a folder containing many documents does not produce an excessively long and unwieldy list every time:

- The main menu shows at most the five most recently used documents.
- **“All documents…”** opens the complete document list.
- The complete list is read from the shared TreeSheets folder.
- Filenames are sorted alphabetically and can be filtered using a search field.
- The `.cts` extension is recognized case-insensitively.
- Recently opened or saved filenames are stored in `.treesheets-recent` in the same folder. Up to 30 names are stored; the interface displays the five most recent.
- The native Android file picker for arbitrary TreeSheets documents has been removed. Selection of `.cts` documents takes place inside the designated folder.

The Open/Save code also checks that Android document paths remain inside the designated TreeSheets directory. Save and Save As are not supposed to create files accidentally in private storage or another arbitrary app directory.

### 3.3 Lobster files and other inputs

The Android system picker is retained for selecting a Lobster script. A selected `.lobster` file is first imported into the shared TreeSheets folder. Editing and execution then use this local copy. If a file with the same name already exists, the user is asked before it is replaced.

XML files can be selected as import sources through the system file picker. The imported content is opened as a new TreeSheets document; the source file is not overwritten as a TreeSheets file.

## 4. Export features

### 4.1 Text and structured exports

The Android core interface exposes the existing export functionality of the original TreeSheets `Sheet` object. The desktop core exporter is included in the headless Android core and made accessible to the mobile app through the C ABI.

Supported formats:

| Format | Behavior |
|---|---|
| XML | TreeSheets XML export |
| HTML | HTML export |
| HTML with image files | HTML plus separate image files |
| HTML with embedded images | HTML with embedded image data |
| HTML bullets | List/bullet variant of the HTML export |
| HTML outline | Outline variant of the HTML export |
| TXT | Indented text |
| CSV | Comma-separated table values |
| TSV | Tab-separated table values |

The HTML variants use the existing TreeSheets export modes. HTML export with separate images creates additional image files; the embedded-image variant is intended to produce a single, self-contained HTML document.

### 4.2 PNG export

PNG export draws the document through the app's Flutter drawing path. It does not take a screenshot of the currently visible screen. Instead, it renders the document's drawing-operation stream into an image file.

Available scale factors:

- 50%;
- 100%;
- 200%;
- 400%.

The available choices are constrained by the document dimensions. Export is limited to a maximum edge length of 8192 pixels and a maximum total area of 16 megapixels. This avoids excessive memory requirements on mobile devices. A scale factor that would exceed these limits is not offered.

### 4.3 PDF export: vector-based implementation

PDF export is an additional Dart implementation in `scripts/pdf_export.dart`. It uses the same `Sheet.render()` operation stream that is consumed by the on-screen painter. The document is not first rasterized into a complete bitmap and then inserted into the PDF as an image.

The implementation interprets the drawing operations and translates them into PDF graphics operations:

- lines and polylines;
- filled and/or outlined polygons;
- rectangles and rounded rectangles;
- ellipses;
- Bézier connections;
- cell images as separately embedded PDF image objects;
- text as PDF text with embedded font files;
- scaling operations from the TreeSheets drawing stream.

Drawing order, colors, coordinates, stroke widths, and scaling states are taken from the operation stream. Cell images are loaded beforehand and embedded in the PDF. Flutter text measurements are used for positioning and width adjustment. The app bundles Roboto Regular, Bold, Italic, and Bold-Italic, as well as Roboto Mono; these same font files are available to the Flutter renderer and PDF exporter.

PDF page dimensions are proportionally limited so that no page exceeds 14,400 pt. Invalid or truncated drawing-operation data results in an export error rather than uncontrolled access outside the operation stream.

**Difference and limitation compared with the screen:** Vector shapes remain scalable in the PDF. Text is emitted as PDF text, but final glyph rasterization depends on the PDF viewer. Pixel-identical output compared with Skia on every device or viewer is therefore not guaranteed. The Android/Flutter font files may also differ in detail from desktop fonts.

### 4.4 Replacing existing files

The additional export dialogs request a filename. If the destination file already exists, replacement must be confirmed. The user can cancel the operation. Exports are stored in the Android TreeSheets folder.

## 5. XML import

The Android core was originally headless and did not include the desktop application's XML importer in the form required by the app. XML import was added by bringing the original TreeSheets XML parser logic into the core port and exposing it to Dart/Flutter through an additional C ABI function.

wxWidgets is still built without a GUI. Only XML support and the built-in Expat implementation are enabled; `wx/xml` is additionally linked with the TreeSheets core. This does not introduce a wxWidgets windowing or desktop GUI system into the Android app.

The importer handles, among other things:

- nested cells and grids;
- cell text and rich-text runs;
- text-formatting bits and relative text sizes;
- foreground and background colors;
- cell types, notes, and formulas;
- horizontal and vertical alignment;
- grid settings such as folding, border color, and outer spacing;
- the nesting-depth limit provided by the original parser.

Two import variants are available from the menu and correspond to the desktop actions:

1. **Import XML…** – normal TreeSheets XML import;
2. **Import XML (including attributes)…** – import that also includes XML attributes as additional content, corresponding to the alternative original import mode.

The XML file is selected through a file picker. The parser loads the file and creates a new TreeSheets core document from it. This is an actual import, not merely a renaming of the file to `.cts`.

## 6. Lobster scripting directly in the app

### 6.1 Runtime architecture

Lobster is integrated directly into the native TreeSheets core library. The Flutter app communicates with the runtime through FFI in the same process.

This Android integration has:

- no scripting server;
- no separate Lobster process;
- no socket or agent interface;
- no external Termux installation.

The runtime uses Lobster `v2026.9`, matching the official TreeSheets configuration. Standard modules are embedded in the native library, so `import std` does not require a separate module installation. The Android adaptation removes the SDL dependency from Lobster's Android platform code because Flutter provides the storage paths and app integration. The Lobster JIT/TinyCC path is enabled for scripts executed at runtime.

The native C ABI exposes the functions required by Flutter. The mobile adapter maps the TreeSheets scripting API to the core and passes the currently open document and output directory.

### 6.2 Menu, examples, and script selection

The Lobster menu provides options to run, create, and edit scripts, as well as the official example scripts:

- `Statistics.lobster`;
- `Export JSON.lobster`.

Custom scripts can be selected through the Android system file picker. The selected file is copied into `Documents/treesheets`. A script with the same name is replaced only after confirmation. New scripts are created directly in the shared folder.

### 6.3 Integrated script editor

The app includes a simple editor for `.lobster` files with:

- line numbers;
- synchronized scrolling between line numbers and text;
- script text editing;
- a Run button;
- display of runtime errors and status messages.

The editor works with the script file stored in the TreeSheets folder. Imported scripts are therefore not merely opened temporarily.

### 6.4 Script file output

Scripts that request a filename from the user through the TreeSheets API receive a Flutter filename dialog. The app asks for a name rather than an arbitrary path and stores the output in the shared TreeSheets folder. Existing destination files require confirmation before replacement. For JSON output, the `.json` extension is appended if it is missing.

### 6.5 Official example tests

The app includes a test run for the two official examples. It creates a temporary TreeSheets document, runs `Statistics.lobster`, and checks the expected statistics components. It then runs `Export JSON.lobster` and checks the generated JSON file for the expected cell content. The temporary test file is removed afterwards.

This test code is a targeted check of the integrated runtime and examples. It does not replace testing arbitrary Lobster scripts.

## 7. Optional Dark Mode – display only

The Android app has an optional Dark Mode switch in its menu. The setting is stored natively in Android SharedPreferences under the key `dark_mode` and read again on the next launch.

The interface uses light and dark Flutter `ThemeData` configurations. In addition, the TreeSheets sheet painter receives a display mode: colors read from the document are adjusted through an HSL lightness inversion for on-screen rendering. The painter takes the mode into account when redrawing; the text-color cache also uses the color that is actually displayed.

**Important:** Dark Mode does not modify stored cell colors or export data. PNG and PDF exports continue to use the document's original colors; text and HTML exports are not recolored by the display setting either. Dark Mode is therefore a display option, not a document conversion.

The preference is loaded before `runApp()`. `WidgetsFlutterBinding.ensureInitialized()` is called first. Saving the setting uses a synchronous Android `SharedPreferences.commit()` call so that successful persistence can be confirmed.

## 8. Build and patch sequence

The workflow is located at [`.github/workflows/android.yml`](.github/workflows/android.yml).

The process is:

1. Check out this repository.
2. Set up Flutter Stable and Java 21 (Temurin).
3. Clone the official TreeSheets repository.
4. Check out the upstream commit listed above and initialize submodules recursively.
5. Run `scripts/patch_android.py`.
6. Create the Android release build with `flutter build apk --release --target-platform android-arm64`.
7. Upload the APK as the Actions artifact `treesheets2-android-arm64`.

`patch_android.py` applies the Android, storage, theme, PNG, and PDF changes. It then runs the additional patch scripts:

- `export_patch.py` – exposes the original text/HTML export functions in the core;
- `lobster_core_patch.py` – integrates the native Lobster runtime, mobile API, menu, editor, and example tests;
- `xml_import_patch.py` – adds the XML parser, FFI function, and import menu.

`pdf_export.dart` is copied into the Flutter source tree. For many source modifications, the scripts check that the expected upstream location occurs exactly once. If the pinned upstream code changes, the patch is therefore intended to fail explicitly rather than silently modifying the wrong location.

The workflow uses a concurrency group so that several quick commits do not start multiple complete NDK builds in parallel. The Flutter build cache is used.

## 9. Versioning and rollback

- **Branch `r1`:** Backup state from before the Dark Mode extension; contains the Android feature set integrated up to that point.
- **`main`:** Ongoing development, including optional Dark Mode and its persistence correction.

Branch `r1` is a rollback point, not a separate APK build or a version guarantee for a published release.

## 10. Verification status and known limitations

The source contains build and runtime checks for individual areas, but these do not fully prove every property. Before a release, at least the following should be checked on an ARM64 device using the actual APK:

1. Access to `Documents/treesheets` after granting the Android special permission;
2. Open, Save, Save As, recent history, and search with many `.cts` files;
3. Import of a representative TreeSheets XML document in both import modes;
4. HTML export with embedded images and HTML export with separate image files;
5. PNG export at multiple resolutions and with large documents;
6. PDF export with text, rich text, all supported shapes, scaling, and embedded images; check text selection and vector sharpness in multiple PDF viewers;
7. Lobster editor, execution of custom scripts, file output, and both official example scripts;
8. Toggle Dark Mode, fully close and restart the app, and verify that the setting persists and PNG/PDF still use the original colors.

For PDF export, a visual comparison with the on-screen rendering is useful. Pixel-by-pixel comparison is not the sole quality criterion because rasterization and font rendering differ. The important criteria are correct geometry, ordering, colors, text content, image orientation, and scaling.

---

## Summary of changes compared with the official TreeSheets source

| Area | Official baseline | Android extension in this repository |
|---|---|---|
| Platform | Multiple upstream platforms | CI target restricted to Android ARM64 APK |
| Native ABIs | Upstream/toolchain packaging | APK contains only `arm64-v8a` |
| Document path | App documents directory in Flutter frontend | Shared `Documents/treesheets` folder |
| Open | Standard file picker/file list | Five recent files plus searchable complete list |
| History | No Android folder index as described here | `.treesheets-recent` in the document folder |
| Export | Upstream core text/HTML export | Made available to Android frontend through FFI |
| PNG | No Android resolution selector as described here | 50/100/200/400%, with size limits |
| PDF | No corresponding Android vector PDF path | Original drawing-operation stream interpreted as PDF vectors, text, and images |
| XML import | Desktop importer, not enabled in this headless Android path | Original parser in wxBase core, plus FFI and two import modes |
| Lobster | Upstream integration is not this in-app Flutter runtime | Embedded native runtime, FFI, mobile API adapter, editor, and tests |
| Dark Mode | No persistent Android display option as described here | Persistent UI/sheet display recoloring without changing export colors |

## License and origin

TreeSheets and its third-party components retain their respective upstream licenses. The build patches and additional Android files are documented in this repository. The license terms of the integrated components, especially Lobster, wxWidgets/Expat, Flutter dependencies, and bundled font files, must also be observed.
