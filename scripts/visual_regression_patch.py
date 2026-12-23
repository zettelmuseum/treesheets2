#!/usr/bin/env python3
"""Add a CI-only renderer/PDF visual regression mode to the Flutter app."""
from pathlib import Path
import sys

mobile = Path(sys.argv[1]) / "mobile"
main = mobile / "lib" / "main.dart"
source = main.read_text()
anchor = "Future<void> main(List<String> args) async {"
if source.count(anchor) != 1:
    raise SystemExit("Could not locate Flutter main() exactly once")

helper = r"""
Future<void> _runVisualRegression(String outputDirectory) async {
  final output = Directory(outputDirectory);
  await output.create(recursive: true);
  stderr.writeln('VISUAL: loading tutorial');
  final sheet = Sheet.tutorial('en');
  stderr.writeln('VISUAL: tutorial loaded');
  try {
    final size = sheet.size;
    if (!size.width.isFinite || !size.height.isFinite ||
        size.width <= 0 || size.height <= 0) {
      throw StateError('Tutorial has invalid dimensions: $size');
    }

    // Render the exact full-document operation stream through the same
    // SheetPainter used by the on-screen Android app.
    stderr.writeln('VISUAL: rendering operation stream');
    final ops = sheet.render(Rect.fromLTWH(0, 0, size.width, size.height));
    stderr.writeln('VISUAL: ${ops.length} operations');
    await SheetPainter.prepareImages(ops);
    stderr.writeln('VISUAL: images prepared');
    final recorder = ui.PictureRecorder();
    final canvas = ui.Canvas(recorder);
    SheetPainter(ops, 1.0).paint(canvas, size);
    final picture = recorder.endRecording();
    stderr.writeln('VISUAL: original picture recorded');
    try {
      final image = await picture.toImage(size.width.ceil(), size.height.ceil());
      try {
        final data = await image.toByteData(format: ui.ImageByteFormat.png);
        if (data == null) throw StateError('Could not encode reference PNG');
        await File('${output.path}/original.png').writeAsBytes(
          data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes),
          flush: true,
        );
      } finally {
        image.dispose();
      }
    } finally {
      picture.dispose();
    }

    // Export the same Sheet object, without reloading or changing its layout.
    stderr.writeln('VISUAL: exporting PDF');
    final pdf = await SheetPdfExporter.export(sheet);
    stderr.writeln('VISUAL: PDF exported (${pdf.length} bytes)');
    await File('${output.path}/export.pdf').writeAsBytes(pdf, flush: true);
    stderr.writeln('Visual regression source size: ${size.width} × ${size.height}');
    stderr.writeln('Wrote original.png and export.pdf to ${output.path}');
  } finally {
    sheet.close();
  }
}

"""
source = source.replace(anchor, helper + anchor)
source = source.replace(
    anchor,
    anchor + """
  WidgetsFlutterBinding.ensureInitialized();
""",
)
needle = """  runApp(TreeSheetsApp(args.isEmpty ? null : args.first));"""
replacement = """  if (args.isNotEmpty && args.first == '--visual-regression') {
    try {
      await _runVisualRegression(args.length > 1 ? args[1] : 'visual-regression');
    } catch (error, stack) {
      stderr.writeln('Visual regression generation failed: $error');
      stderr.writeln(stack);
      exitCode = 1;
    }
    // A Flutter desktop embedder keeps its event loop alive after the test
    // helper has finished. Exit explicitly so CI can continue to PDF rasterization.
    exit(exitCode);
  }
  runApp(TreeSheetsApp(args.isEmpty ? null : args.first));"""
if source.count(needle) != 1:
    raise SystemExit("Could not locate runApp() exactly once")
source = source.replace(needle, replacement)
main.write_text(source)
