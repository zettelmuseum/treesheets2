# Executed by patch_android.py after storage patch.
# Reuse the desktop text exporter in the mobile core (including HTML image sidecars).
doc = (p.parent / "src/document.h").read_text()
sheet = p.parent / "src/sheet.h"
s = sheet.read_text()
a = doc.index("    wxString ExportText(")
b = doc.index("\n    // Takes effect with the next save.", a)
# The desktop exporter refers to System, which is not included in the headless
# Android core. NewName is defined by Shared, the base used by both frontends.
exporter = doc[a:b].replace("treesheets::System::NewName(filename)", "Shared::NewName(filename)")
a = doc.index("    bool ExportAllImages(")
b = doc.index("\n    }", a) + len("\n    }")
exporter += "\n" + doc[a:b] + "\n"
idx = s.rfind("\n};")
if idx < 0: raise RuntimeError("Sheet end not found")
s = s[:idx] + "\n" + exporter + s[idx:]
sheet.write_text(s)
cap = p.parent / "src/capi.h"
with cap.open("a") as f:
    f.write("""
TS_API const char *ts_export(Core *doc, const char *filename, const char *format) {
    const std::map<std::string, int> formats = {
        {"xml", A_EXPXML}, {"html", A_EXPHTMLT}, {"html-images", A_EXPHTMLTE},
        {"html-embedded", A_EXPHTMLTI},
        {"html-bullets", A_EXPHTMLB}, {"html-outline", A_EXPHTMLO},
        {"txt", A_EXPTEXT}, {"csv", A_EXPCSV}, {"tsv", A_EXPTSV}
    };
    auto it = formats.find(format);
    if (it == formats.end()) { return Utf8(_("Unknown export format.")).c_str(); }
    return Utf8(doc->ExportText(wxString::FromUTF8(filename), it->second, doc->root.get())).c_str();
}
""")
replace("lib/core.dart", "final _backup = _lib", """final _export = _lib.lookupFunction<
    Pointer<Utf8> Function(Pointer, Pointer<Utf8>, Pointer<Utf8>),
    Pointer<Utf8> Function(Pointer, Pointer<Utf8>, Pointer<Utf8>)>('ts_export');
final _backup = _lib""")
replace("lib/core.dart", "  // Writes a copy, which doesn't count as saved.",
        """  String exportText(String path, String format) => using((arena) =>
      _export(_doc, path.toNativeUtf8(allocator: arena),
          format.toNativeUtf8(allocator: arena)).toDartString());

  // Writes a copy, which doesn't count as saved.""")
replace("lib/main.dart",
        "  static final _images = <int, ui.Image?>{};\n  static final _texts = <(String, int, int, int), TextPainter>{};",
        """  static final _images = <int, ui.Image?>{};
  static final _imageLoads = <int, Future<ui.Image>>{};
  static final _texts = <(String, int, int, int), TextPainter>{};

  static Future<ui.Image> _loadImage(int i) {
    final cached = _images[i];
    if (cached != null) return Future.value(cached);
    return _imageLoads.putIfAbsent(i, () {
      _images[i] = null;
      final ready = Completer<ui.Image>();
      ui.decodeImageFromList(Sheet.image(i), (image) {
        _images[i] = image;
        _loaded.value++;
        ready.complete(image);
      });
      return ready.future;
    });
  }

  static Future<void> prepareImages(Int32List ops) async {
    final indexes = <int>{};
    var i = 0;
    int take() {
      if (i >= ops.length) throw FormatException('Incomplete drawing operation');
      return ops[i++];
    }
    void skip(int count) {
      if (count < 0 || count > ops.length - i) {
        throw FormatException('Invalid drawing operation at offset $i');
      }
      i += count;
    }
    while (i < ops.length) {
      final code = take();
      if (code < 0 || code >= Op.values.length) {
        throw FormatException('Unknown drawing operation at offset ${i - 1}');
      }
      switch (Op.values[code]) {
        case Op.pen: skip(3);
        case Op.noPen:
        case Op.noBrush: break;
        case Op.brush:
        case Op.textColor: skip(1);
        case Op.font: skip(2);
        case Op.text:
          skip(2);
          final count = take();
          skip(count);
        case Op.line: skip(4);
        case Op.lines:
        case Op.polygon:
          final count = take();
          if (count < 0 || count > (ops.length - i) ~/ 2) {
            throw FormatException('Invalid point count at offset $i');
          }
          skip(count * 2);
        case Op.rect: skip(4);
        case Op.roundedRect: skip(5);
        case Op.ellipse: skip(4);
        case Op.picture:
          final image = take();
          final fold = take();
          skip(4);
          if (fold == 0 && image >= 0) indexes.add(image);
        case Op.bend: skip(3);
        case Op.scale: skip(2);
      }
    }
    await Future.wait<ui.Image>(indexes.map(_loadImage));
  }""")
replace("lib/main.dart",
        """  ui.Image? _image(int i) {
    if (_images.containsKey(i)) return _images[i];
    _images[i] = null;
    ui.decodeImageFromList(Sheet.image(i), (image) {
      _images[i] = image;
      _loaded.value++;
    });
    return null;
  }""",
        """  ui.Image? _image(int i) {
    final image = _images[i];
    if (image != null) return image;
    unawaited(_loadImage(i).then<void>((_) {}));
    return null;
  }""")

replace("lib/main.dart", "  void _new() => _show(Sheet.create(3, 3));", """
  Future<void> _exportPng() async {
    final size = sheet.size;
    bool fits(double scale) {
      final width = (size.width * scale).round();
      final height = (size.height * scale).round();
      return width > 0 && height > 0 && width <= 8192 && height <= 8192 &&
          width <= (16 * 1024 * 1024) ~/ height;
    }

    const scales = <(double, String)>[
      (0.5, '50% — small'),
      (1.0, '100% — standard'),
      (2.0, '200% — high resolution'),
      (4.0, '400% — maximum detail'),
    ];
    final choices = scales.where((choice) => fits(choice.$1)).toList();
    if (choices.isEmpty) {
      _redraw('The document is too large for PNG export');
      return;
    }
    final scale = await showDialog<double>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('PNG resolution'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final choice in choices)
              ListTile(
                dense: true,
                title: Text(choice.$2),
                subtitle: Text(
                  (size.width * choice.$1).round().toString() + ' × ' +
                      (size.height * choice.$1).round().toString() + ' px',
                ),
                onTap: () => Navigator.pop(context, choice.$1),
              ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        ],
      ),
    );
    if (scale == null || !mounted) return;

    final entered = await _ask(
      'Export PNG',
      'Name of the exported file',
      text: sheet.name.replaceFirst(RegExp(r'\\.cts$'), '') + '.png',
    );
    if (entered == null || entered.trim().isEmpty) return;
    if (entered.contains('/') || entered.contains(String.fromCharCode(92))) {
      _redraw('Please enter a filename, not a path');
      return;
    }
    final filename = entered.toLowerCase().endsWith('.png') ? entered : entered + '.png';
    final path = (await _folder()) + '/' + filename;
    if (await File(path).exists()) {
      if (!mounted) return;
      final overwrite = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Replace file?'),
          content: Text(filename),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Replace')),
          ],
        ),
      );
      if (overwrite != true) return;
    }

    final pixelWidth = (size.width * scale).round();
    final pixelHeight = (size.height * scale).round();
    try {
      final ops = sheet.render(Rect.fromLTWH(0, 0, size.width, size.height));
      await SheetPainter.prepareImages(ops);

      final recorder = ui.PictureRecorder();
      final canvas = ui.Canvas(recorder);
      canvas.scale(scale);
      SheetPainter(ops, scale).paint(canvas, size);
      final picture = recorder.endRecording();
      try {
        final image = await picture.toImage(pixelWidth, pixelHeight);
        try {
          final data = await image.toByteData(format: ui.ImageByteFormat.png);
          if (data == null) throw StateError('Could not encode PNG');
          await File(path).writeAsBytes(
            data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes),
            flush: true,
          );
        } finally {
          image.dispose();
        }
      } finally {
        picture.dispose();
      }
      if (mounted) {
        _redraw('Exported ' + filename + ' (' + pixelWidth.toString() + ' × ' +
            pixelHeight.toString() + ' px)');
      }
    } catch (e) {
      if (mounted) _redraw('PNG export failed: $e');
    }
  }

  Future<void> _exportDocument(String format) async {
    final ext = format.startsWith('html') ? 'html' : format;
    final name = await _ask('Export', 'Name of the exported file',
        text: '${sheet.name.replaceFirst(RegExp(r'\\.cts$'), '')}.$ext');
    if (name == null || name.isEmpty) return;
    if (name.contains('/') || name.contains('\\\\')) {
      _redraw('Please enter a filename, not a path');
      return;
    }
    final path = '${await _folder()}/$name';
    if (await File(path).exists()) {
      if (!mounted) return;
      final overwrite = await showDialog<bool>(context: context, builder: (context) =>
        AlertDialog(title: const Text('Replace file?'), content: Text(name), actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Replace')),
        ]));
      if (overwrite != true) return;
    }
    final status = sheet.exportText(path, format);
    if (mounted) _redraw(status.isEmpty ? 'Exported $name' : status);
  }

  void _new() => _show(Sheet.create(3, 3));""")
replace("lib/main.dart", "              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),",
        """              SubmenuButton(
                menuChildren: [
                  MenuItemButton(onPressed: _exportPng, child: const Text('PNG image…')),
                  for (final (format, label) in const [
                    ('xml', 'XML'), ('html', 'HTML (tables + styling)'),
                    ('html-images', 'HTML (with images, separate files)'),
                    ('html-embedded', 'HTML (embedded images, single file)'),
                    ('html-bullets', 'HTML (bullets)'),
                    ('html-outline', 'HTML (outline)'), ('txt', 'Indented text'),
                    ('csv', 'CSV'), ('tsv', 'TSV'),
                  ])
                    MenuItemButton(onPressed: () => _exportDocument(format), child: Text(label)),
                ],
                child: const Text('Export'),
              ),
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""")
