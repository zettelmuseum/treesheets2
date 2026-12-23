#!/usr/bin/env python3
"""Apply Android-only changes to the pinned upstream checkout."""
from pathlib import Path
import os
import shutil
import urllib.request
import sys
p = Path(sys.argv[1]) / "mobile"

def replace(path, old, new):
    f = p / path
    s = f.read_text()
    if s.count(old) != 1:
        raise RuntimeError(f"Expected one match in {f}: {old!r}")
    f.write_text(s.replace(old, new))

def replace_all(path, old, new):
    f = p / path
    s = f.read_text()
    count = s.count(old)
    if count < 1:
        raise RuntimeError(f"Expected at least one match in {f}: {old!r}")
    f.write_text(s.replace(old, new))

replace("android/app/build.gradle.kts",
        "        targetSdk = flutter.targetSdkVersion",
        """        targetSdk = flutter.targetSdkVersion
        ndk { abiFilters += "arm64-v8a" }""")

# Exclude any secondary native ABIs from the final APK. The external CMake build can
# otherwise package extra TreeSheetsCore libraries despite Flutter's arm64 target.
replace("android/app/build.gradle.kts",
        "    buildTypes {",
        """    packaging {
        jniLibs {
            excludes += setOf(
                "**/armeabi-v7a/**",
                "**/x86/**",
                "**/x86_64/**"
            )
        }
    }

    buildTypes {""")

replace("android/app/src/main/AndroidManifest.xml",
        '<application',
        '<uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE" />\n    <application')
replace("android/app/src/main/kotlin/com/strlen/treesheets/MainActivity.kt",
        'import io.flutter.embedding.android.FlutterActivity\n\nclass MainActivity : FlutterActivity()',
        '''import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import android.app.Activity
import android.os.Build
import android.os.Environment
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.provider.OpenableColumns

class MainActivity : FlutterActivity() {
    private var lobsterPickerResult: MethodChannel.Result? = null
    private val lobsterPickerRequestCode = 8246

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "treesheets/storage")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "hasAccess" -> result.success(Build.VERSION.SDK_INT < 30 || Environment.isExternalStorageManager())
                    "requestAccess" -> {
                        if (Build.VERSION.SDK_INT >= 30 && !Environment.isExternalStorageManager()) {
                            try {
                                startActivity(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                                    Uri.parse("package:" + packageName)
                                ))
                            } catch (e: Exception) {
                                result.error("settings", e.toString(), null)
                                return@setMethodCallHandler
                            }
                        }
                        result.success(true)
                    }
                    "pickLobsterScript" -> {
                        if (lobsterPickerResult != null) {
                            result.error("picker_busy", "A file selection is already active.", null)
                        } else {
                            lobsterPickerResult = result
                            val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                                addCategory(Intent.CATEGORY_OPENABLE)
                                type = "*/*"
                                putExtra(Intent.EXTRA_TITLE, "Choose a .lobster script")
                            }
                            try {
                                startActivityForResult(intent, lobsterPickerRequestCode)
                            } catch (e: Exception) {
                                lobsterPickerResult = null
                                result.error("picker_failed", e.toString(), null)
                            }
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    @Deprecated("Deprecated in Android")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == lobsterPickerRequestCode) {
            val callback = lobsterPickerResult
            lobsterPickerResult = null
            if (callback == null) return
            if (resultCode != Activity.RESULT_OK || data?.data == null) {
                callback.success(null)
                return
            }
            try {
                val uri = data.data!!
                val displayName = contentResolver.query(
                    uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null
                )?.use { cursor ->
                    if (cursor.moveToFirst()) cursor.getString(0) else null
                }
                val fallbackName = uri.lastPathSegment
                    ?.substringAfterLast(':')
                    ?.substringAfterLast('/')
                    ?.takeIf { it.isNotBlank() } ?: "selected-file"
                val name = displayName?.takeIf { it.isNotBlank() } ?: fallbackName
                val bytes = contentResolver.openInputStream(uri)?.use { it.readBytes() }
                    ?: throw IllegalStateException("Could not read the selected document.")
                callback.success(mapOf("name" to name, "bytes" to bytes))
            } catch (e: Exception) {
                callback.error("read_failed", e.toString(), null)
            }
            return
        }
        super.onActivityResult(requestCode, resultCode, data)
    }
}''')

replace("lib/main.dart",
        'Future<String> _folder() async => (await getApplicationDocumentsDirectory()).path;',
        '''Future<String> _folder() async {
    if (Platform.isAndroid) {
      final dir = Directory('/storage/emulated/0/Documents/treesheets');
      await dir.create(recursive: true);
      return dir.path;
    }
    return (await getApplicationDocumentsDirectory()).path;
  }''')

replace("lib/main.dart", '    if (_ios) {\n      _documents.setMethodCallHandler',
        '''    if (Platform.isAndroid) {
      WidgetsBinding.instance.addPostFrameCallback((_) async {
        const channel = MethodChannel('treesheets/storage');
        if (await channel.invokeMethod<bool>('hasAccess') != true && mounted) {
          await channel.invokeMethod('requestAccess');
        }
      });
    }
    if (_ios) {
      _documents.setMethodCallHandler''')

replace("pubspec.yaml", "  image: ^4.13.1", "  image: ^4.13.1\n  pdf: ^3.14.0")
replace("pubspec.yaml", "flutter:\n\n  # The following line ensures that the Material Icons font", """flutter:
  fonts:
    - family: TreeSheetsRoboto
      fonts:
        - asset: assets/fonts/Roboto-Regular.ttf
        - asset: assets/fonts/Roboto-Bold.ttf
          weight: 700
        - asset: assets/fonts/Roboto-Italic.ttf
          style: italic
        - asset: assets/fonts/Roboto-BoldItalic.ttf
          weight: 700
          style: italic
    - family: TreeSheetsMono
      fonts:
        - asset: assets/fonts/RobotoMono-Regular.ttf

  # The following line ensures that the Material Icons font""")
replace("lib/core.dart", "fontFamily: style & styleFixed != 0 ? 'monospace' : null,", "fontFamily: style & styleFixed != 0 ? 'TreeSheetsMono' : 'TreeSheetsRoboto',")

# Optional display-only dark mode; exporters continue to use original sheet colors.
replace("android/app/src/main/kotlin/com/strlen/treesheets/MainActivity.kt",
        '                    "pickLobsterScript" -> {',
        """                    "getDarkMode" -> result.success(
                        getSharedPreferences("treesheets", MODE_PRIVATE).getBoolean("dark_mode", false)
                    )
                    "setDarkMode" -> {
                        val enabled = call.argument<Boolean>("enabled") ?: false
                        val saved = getSharedPreferences("treesheets", MODE_PRIVATE)
                            .edit().putBoolean("dark_mode", enabled).commit()
                        result.success(saved)
                    }
                    "pickLobsterScript" -> {""")

replace("lib/main.dart",
        "Future<void> main(List<String> args) async {",
        "final _darkMode = ValueNotifier(false);\n\nFuture<void> main(List<String> args) async {")
replace("lib/main.dart",
        "  runApp(TreeSheetsApp(args.isEmpty ? null : args.first));\n}\n\nclass TreeSheetsApp extends StatelessWidget {\n  final String? filename;\n  const TreeSheetsApp(this.filename, {super.key});\n\n  @override\n  Widget build(BuildContext context) => MaterialApp(\n    title: 'TreeSheets',\n    theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF5B7FA6))),\n    home: SheetPage(filename),\n  );\n}",
        """  WidgetsFlutterBinding.ensureInitialized();
  if (Platform.isAndroid) {
    try {
      _darkMode.value = await const MethodChannel('treesheets/storage')
          .invokeMethod<bool>('getDarkMode') ?? false;
    } catch (_) {}
  }
  runApp(TreeSheetsApp(args.isEmpty ? null : args.first));
}

class TreeSheetsApp extends StatelessWidget {
  final String? filename;
  const TreeSheetsApp(this.filename, {super.key});

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<bool>(
    valueListenable: _darkMode,
    builder: (context, darkMode, _) => MaterialApp(
      title: 'TreeSheets',
      theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF5B7FA6), brightness: Brightness.light)),
      darkTheme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF5B7FA6), brightness: Brightness.dark)),
      themeMode: darkMode ? ThemeMode.dark : ThemeMode.light,
      home: SheetPage(filename),
    ),
  );
}""")
replace("lib/main.dart",
        """  @override
  Widget build(BuildContext context) {
    final size = sheet.size;
    return Scaffold(""",
        """  Future<void> _toggleDarkMode() async {
    final enabled = !_darkMode.value;
    _darkMode.value = enabled;
    if (!Platform.isAndroid) return;
    try {
      await const MethodChannel('treesheets/storage')
          .invokeMethod<bool>('setDarkMode', {'enabled': enabled});
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    final size = sheet.size;
    return Scaffold(""")

replace("lib/main.dart",
        """            menuChildren: [
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""",
        """            menuChildren: [
              MenuItemButton(
                leadingIcon: Icon(_darkMode.value ? Icons.dark_mode : Icons.light_mode),
                onPressed: _toggleDarkMode,
                child: Text(_darkMode.value ? 'Dark mode: On' : 'Dark mode: Off'),
              ),
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""")

replace("lib/main.dart",
        """                              painter: SheetPainter(
                                ops,
                                drawnscale * MediaQuery.devicePixelRatioOf(context),
                              ),""",
        """                              painter: SheetPainter(
                                ops,
                                drawnscale * MediaQuery.devicePixelRatioOf(context),
                                darkMode: _darkMode.value,
                              ),""")

replace("lib/main.dart",
        """  final double scale; // about how many pixels of the screen one of the layout takes
  SheetPainter(this.ops, this.scale) : super(repaint: _loaded);""",
        """  final double scale; // about how many pixels of the screen one of the layout takes
  final bool darkMode;
  SheetPainter(this.ops, this.scale, {this.darkMode = false}) : super(repaint: _loaded);

  Color _displayColor(int value) {
    final color = tsColor(value);
    if (!darkMode) return color;
    final hsl = HSLColor.fromColor(color);
    return hsl.withLightness(1.0 - hsl.lightness).toColor();
  }""")

replace("lib/main.dart",
        """  TextPainter _text(String s, int size, int style, int color) {
    if (_texts.length > 5000) _texts.clear();
    return _texts.putIfAbsent(
      (s, size, style, color),
      () => TextPainter(
        text: TextSpan(text: s, style: fontStyle(size, style, tsColor(color))),""",
        """  TextPainter _text(String s, int size, int style, int color) {
    if (_texts.length > 5000) _texts.clear();
    final displayColor = _displayColor(color);
    return _texts.putIfAbsent(
      (s, size, style, displayColor.toARGB32()),
      () => TextPainter(
        text: TextSpan(text: s, style: fontStyle(size, style, displayColor)),""")

replace_all("lib/main.dart", "tsColor(next())", "_displayColor(next())")
replace("lib/main.dart", "tsColor(textcolor)", "_displayColor(textcolor)")
replace_all("lib/main.dart", "const Color(0xFF808080)", "_displayColor(0x808080)")
replace("lib/main.dart",
        "  bool shouldRepaint(SheetPainter old) => old.ops != ops;",
        "  bool shouldRepaint(SheetPainter old) => old.ops != ops || old.darkMode != darkMode;")
replace("lib/main.dart", "import 'core.dart';", "import 'core.dart';\nimport 'pdf_export.dart';")

# Bundle deterministic font files from the exact Flutter SDK used for the build.
# The same files are registered with Flutter and embedded in exported PDFs.
font_dir = p / "assets" / "fonts"
font_dir.mkdir(parents=True, exist_ok=True)
material_fonts = Path(os.environ["FLUTTER_ROOT"]) / "bin" / "cache" / "artifacts" / "material_fonts"
for filename in ("Roboto-Regular.ttf", "Roboto-Bold.ttf", "Roboto-Italic.ttf", "Roboto-BoldItalic.ttf"):
    source = material_fonts / filename
    if not source.is_file():
        raise RuntimeError(f"Flutter SDK font is missing: {source}")
    shutil.copyfile(source, font_dir / filename)
# Roboto Mono is not part of Flutter's Material font bundle. Pin its source commit.
mono_base = "https://raw.githubusercontent.com/googlefonts/RobotoMono/7bf0b33178844cc7d0c9915b746ece1be7f46bea/fonts/ttf/"
urllib.request.urlretrieve(mono_base + "RobotoMono-Regular.ttf", font_dir / "RobotoMono-Regular.ttf")
mono_license = "https://raw.githubusercontent.com/googlefonts/RobotoMono/7bf0b33178844cc7d0c9915b746ece1be7f46bea/OFL.txt"
urllib.request.urlretrieve(mono_license, font_dir / "RobotoMono-OFL.txt")

# Install the vector PDF renderer in the upstream Flutter app.
pdf_source = Path(__file__).with_name("pdf_export.dart")
(p / "lib" / "pdf_export.dart").write_text(pdf_source.read_text())



exec((Path(__file__).parent / "export_patch.py").read_text())

# Add the PDF handler after the PNG/text export patch, which also extends _new().
replace("lib/main.dart", "  void _new() => _show(Sheet.create(3, 3));", """  Future<void> _exportPdf() async {
    final currentName = sheet.name;
    final baseName = currentName.endsWith('.cts')
        ? currentName.substring(0, currentName.length - 4)
        : currentName;
    final name = await _ask('Export PDF', 'Name of the exported file',
        text: '$baseName.pdf');
    if (name == null || name.trim().isEmpty) return;
    if (name.contains('/') || name.contains(String.fromCharCode(92))) {
      _redraw('Please enter a filename, not a path');
      return;
    }
    final filename = name.toLowerCase().endsWith('.pdf') ? name : '$name.pdf';
    final path = '${await _folder()}/$filename';
    if (await File(path).exists()) {
      if (!mounted) return;
      final overwrite = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
        title: const Text('Replace file?'), content: Text(filename), actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Replace')),
        ]));
      if (overwrite != true) return;
    }
    try {
      final bytes = await SheetPdfExporter.export(sheet);
      await File(path).writeAsBytes(bytes, flush: true);
      if (mounted) _redraw('Exported $filename');
    } catch (e) {
      if (mounted) _redraw('PDF export failed: $e');
    }
  }

  void _new() => _show(Sheet.create(3, 3));""")

# Add the PDF item after export_patch.py has installed the Export submenu.
replace("lib/main.dart",
        "              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),",
        "              MenuItemButton(onPressed: _exportPdf, child: const Text('Export PDF…')),\n              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),")


# Add the in-process Lobster interpreter and app entry points (no server).
exec((Path(__file__).parent / "lobster_core_patch.py").read_text())

# Add the original TreeSheets XML importer to the headless Android core.
exec((Path(__file__).parent / "xml_import_patch.py").read_text())
