// Replays TreeSheets' native drawing-operation stream as real PDF graphics.
// Text remains embedded TrueType text; shapes and paths remain PDF vectors.
// Cell images are individual PDF image XObjects, never a flattened page bitmap.
import 'package:flutter/services.dart';
import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;
import 'package:flutter/painting.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:vector_math/vector_math_64.dart' show Matrix4;
import 'core.dart';

class SheetPdfExporter {
  SheetPdfExporter._();
  static const double _logicalToPdf = 72.0 / 96.0;
  static const double _maxPageDimension = 14400.0;

  static Future<Uint8List> export(Sheet sheet) async {
    final size = sheet.size;
    if (!size.width.isFinite || !size.height.isFinite ||
        size.width <= 0 || size.height <= 0) {
      throw StateError('The document has no valid drawing area.');
    }
    final ops = sheet.render(ui.Offset.zero & size);
    final fontBytes = await _PdfFontBytes.load();
    final pageScale = math.min(
      1.0,
      _maxPageDimension / (math.max(size.width, size.height) * _logicalToPdf),
    );
    final pageWidth = size.width * _logicalToPdf * pageScale;
    final pageHeight = size.height * _logicalToPdf * pageScale;
    if (!pageWidth.isFinite || !pageHeight.isFinite ||
        pageWidth <= 0 || pageHeight <= 0) {
      throw StateError('The document is too large for a PDF page.');
    }

    final document = pw.Document(compress: true);
    document.addPage(pw.Page(
      pageFormat: PdfPageFormat(pageWidth, pageHeight, marginAll: 0),
      margin: pw.EdgeInsets.zero,
      build: (_) => pw.CustomPaint(
        size: PdfPoint(pageWidth, pageHeight),
        painter: (graphics, _) {
          _SheetPdfRenderer(
            graphics: graphics,
            document: document.document,
            ops: ops,
            pageHeight: pageHeight,
            pageScale: pageScale,
            fonts: _PdfFonts(document.document, fontBytes),
          ).paint();
        },
      ),
    ));
    return Uint8List.fromList(await document.save());
  }
}

class _PdfFontBytes {
  final Uint8List regular, bold, italic, boldItalic, monospace;
  const _PdfFontBytes({
    required this.regular, required this.bold, required this.italic,
    required this.boldItalic, required this.monospace,
  });

  static Future<Uint8List> _asset(String path) async {
    final data = await rootBundle.load(path);
    return data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
  }

  static Future<_PdfFontBytes> load() async {
    final values = await Future.wait<Uint8List>([
      _asset('assets/fonts/Roboto-Regular.ttf'),
      _asset('assets/fonts/Roboto-Bold.ttf'),
      _asset('assets/fonts/Roboto-Italic.ttf'),
      _asset('assets/fonts/Roboto-BoldItalic.ttf'),
      _asset('assets/fonts/RobotoMono-Regular.ttf'),
    ]);
    return _PdfFontBytes(
      regular: values[0], bold: values[1], italic: values[2],
      boldItalic: values[3], monospace: values[4],
    );
  }
}

class _PdfFonts {
  final PdfFont regular, bold, italic, boldItalic, monospace;
  _PdfFonts(PdfDocument document, _PdfFontBytes bytes)
      : regular = PdfTtfFont(document, ByteData.sublistView(bytes.regular)),
        bold = PdfTtfFont(document, ByteData.sublistView(bytes.bold)),
        italic = PdfTtfFont(document, ByteData.sublistView(bytes.italic)),
        boldItalic = PdfTtfFont(document, ByteData.sublistView(bytes.boldItalic)),
        monospace = PdfTtfFont(document, ByteData.sublistView(bytes.monospace));

  PdfFont select(int style, String text) {
    final fixed = style & styleFixed != 0;
    final isBold = style & styleBold != 0;
    final isItalic = style & styleItalic != 0;
    final primary = fixed ? monospace :
        isBold ? (isItalic ? boldItalic : bold) :
        (isItalic ? italic : regular);
    if (text.runes.every(primary.isRuneSupported)) return primary;
    final missing = text.runes.where((r) => !primary.isRuneSupported(r))
        .take(8).map((r) => 'U+' + r.toRadixString(16).toUpperCase()).join(', ');
    throw UnsupportedError('Android fonts cannot represent characters: ' + missing);
  }
}

class _SheetPdfRenderer {
  final PdfGraphics graphics;
  final PdfDocument document;
  final Int32List ops;
  final double pageHeight, pageScale;
  final _PdfFonts fonts;
  _SheetPdfRenderer({
    required this.graphics, required this.document, required this.ops,
    required this.pageHeight,
    required this.pageScale, required this.fonts,
  });

  static const double _logicalToPdf = 72.0 / 96.0;
  int _cursor = 0;
  PdfColor? _penColor = const PdfColor(0, 0, 0);
  double _penWidth = 0;
  PdfColor? _brushColor = const PdfColor(0, 0, 0);
  int _textColor = 0, _fontSize = 12, _fontStyle = 0;
  double _scaleX = 1, _scaleY = 1;
  final Map<int, PdfImage> _images = {};

  int _read(String operation, String field) {
    if (_cursor >= ops.length) {
      throw FormatException('Truncated drawing stream at ' + operation +
          ' (' + field + ', offset ' + _cursor.toString() +
          ' of ' + ops.length.toString() + ').');
    }
    return ops[_cursor++];
  }

  void _require(int count, String operation, String field) {
    if (count < 0 || count > ops.length - _cursor) {
      throw FormatException('Invalid drawing stream at ' + operation +
          ' (' + field + '=' + count.toString() + ', remaining=' +
          (ops.length - _cursor).toString() + ').');
    }
  }

  List<ui.Offset> _readPoints(int count, String operation) {
    if (count < 0 || count > (ops.length - _cursor) ~/ 2) {
      throw FormatException('Invalid point count ' + count.toString() +
          ' in operation ' + operation + '.');
    }
    return List<ui.Offset>.generate(count, (_) => ui.Offset(
      _read(operation, 'point.x') + 0.5,
      _read(operation, 'point.y') + 0.5,
    ), growable: false);
  }

  String _readText(int count, String operation) {
    _require(count, operation, 'text length');
    final result = String.fromCharCodes(ops.sublist(_cursor, _cursor + count));
    _cursor += count;
    return result;
  }

  PdfColor _color(int bgr) {
    final argb = 0xFF000000 | ((bgr & 0xFF) << 16) |
        (((bgr >> 8) & 0xFF) << 8) | ((bgr >> 16) & 0xFF);
    return PdfColor.fromInt(argb);
  }

  Matrix4 _screenTransform() {
    final scale = _logicalToPdf * pageScale;
    return Matrix4.identity()
      ..setEntry(0, 0, scale * _scaleX)
      ..setEntry(1, 1, -scale * _scaleY)
      ..setEntry(1, 3, pageHeight);
  }

  void _resetScreenTransform() {
    graphics..restoreContext()..saveContext()..setTransform(_screenTransform());
  }

  void paint() {
    graphics..saveContext()..setTransform(_screenTransform());
    while (_cursor < ops.length) {
      final opOffset = _cursor;
      final code = _read('unknown', 'opcode');
      if (code < 0 || code >= Op.values.length) {
        throw FormatException('Unknown drawing opcode ' + code.toString() +
            ' at offset ' + opOffset.toString() + '.');
      }
      final op = Op.values[code], name = op.name;
      switch (op) {
        case Op.pen:
          _penColor = _color(_read(name, 'color'));
          _penWidth = _read(name, 'width').toDouble();
          _read(name, 'dash style'); // Same as SheetPainter: solid lines.
        case Op.noPen:
          _penColor = null;
        case Op.brush:
          _brushColor = _color(_read(name, 'color'));
        case Op.noBrush:
          _brushColor = null;
        case Op.textColor:
          _textColor = _read(name, 'color');
        case Op.font:
          _fontSize = _read(name, 'size');
          _fontStyle = _read(name, 'style');
        case Op.text:
          final x = _read(name, 'x'), y = _read(name, 'y');
          final length = _read(name, 'length');
          final text = _readText(length, name);
          _drawText(x.toDouble(), y.toDouble(), text, length);
        case Op.line:
          final a = _point(name), b = _point(name);
          if (_penColor != null) {
            _setPen();
            graphics..drawLine(a.dx, a.dy, b.dx, b.dy)..strokePath();
          }
        case Op.lines:
          _drawPolyline(_readPoints(_read(name, 'point count'), name), closed: false);
        case Op.polygon:
          _drawPolyline(_readPoints(_read(name, 'point count'), name), closed: true);
        case Op.rect:
          final x = _read(name, 'x').toDouble();
          final y = _read(name, 'y').toDouble();
          final w = _read(name, 'width').toDouble();
          final h = _read(name, 'height').toDouble();
          _drawRect(x, y, w, h);
        case Op.roundedRect:
          final x = _read(name, 'x') + 0.5;
          final y = _read(name, 'y') + 0.5;
          final w = _read(name, 'width') - 1.0;
          final h = _read(name, 'height') - 1.0;
          final radius = _read(name, 'radius') / 100.0;
          _drawRoundedRect(x.toDouble(), y.toDouble(), w, h, radius);
        case Op.ellipse:
          final x = _read(name, 'x') + 0.5;
          final y = _read(name, 'y') + 0.5;
          final w = _read(name, 'width') - 1.0;
          final h = _read(name, 'height') - 1.0;
          _drawEllipse(x.toDouble(), y.toDouble(), w, h);
        case Op.picture:
          final index = _read(name, 'image index');
          final fold = _read(name, 'fold flag');
          final x = _read(name, 'x').toDouble();
          final y = _read(name, 'y').toDouble();
          final w = _read(name, 'width').toDouble();
          final h = _read(name, 'height').toDouble();
          if (fold != 0) {
            _drawFoldIcon(x, y, w, h);
          } else if (index >= 0) {
            _drawImage(index, x, y, w, h);
          }
        case Op.bend:
          final x = _read(name, 'x') + 0.5;
          final y = _read(name, 'y') + 0.5;
          _drawBend(x.toDouble(), y.toDouble(), _read(name, 'up') != 0);
        case Op.scale:
          _scaleX = _read(name, 'x scale') / 1000.0;
          _scaleY = _read(name, 'y scale') / 1000.0;
          _resetScreenTransform();
      }
    }
    graphics.restoreContext();
  }

  ui.Offset _point(String operation) => ui.Offset(
    _read(operation, 'x') + 0.5, _read(operation, 'y') + 0.5,
  );

  void _setPen() {
    graphics..setStrokeColor(_penColor)..setLineWidth(_penWidth);
  }

  void _drawPolyline(List<ui.Offset> points, {required bool closed}) {
    if (points.isEmpty || (_brushColor == null && _penColor == null)) return;
    void path() {
      graphics.moveTo(points.first.dx, points.first.dy);
      for (final p in points.skip(1)) {
        graphics.lineTo(p.dx, p.dy);
      }
    }
    if (_brushColor != null && closed) {
      graphics.setFillColor(_brushColor);
      if (_penColor != null) {
        _setPen(); path(); graphics.fillAndStrokePath(close: true);
      } else {
        path(); graphics.closePath(); graphics.fillPath();
      }
    } else if (_penColor != null) {
      _setPen(); path(); graphics.strokePath(close: closed);
    }
  }

  void _drawRect(double x, double y, double w, double h) {
    if (_brushColor != null) {
      graphics..setFillColor(_brushColor)..drawRect(x, y, w, h)..fillPath();
    }
    if (_penColor != null) {
      _setPen();
      graphics..drawRect(x + 0.5, y + 0.5, w - 1.0, h - 1.0)..strokePath();
    }
  }

  void _drawRoundedRect(double x, double y, double w, double h, double radius) {
    if (_brushColor == null && _penColor == null) return;
    if (_brushColor != null) graphics.setFillColor(_brushColor);
    if (_penColor != null) _setPen();
    graphics.drawRRect(x, y, w, h, radius, radius);
    if (_brushColor != null && _penColor != null) {
      graphics.fillAndStrokePath(close: true);
    } else if (_brushColor != null) {
      graphics.fillPath();
    } else {
      graphics.strokePath(close: true);
    }
  }

  void _drawEllipse(double x, double y, double w, double h) {
    if (_brushColor == null && _penColor == null) return;
    if (_brushColor != null) graphics.setFillColor(_brushColor);
    if (_penColor != null) _setPen();
    graphics.drawEllipse(x + w / 2, y + h / 2, w / 2, h / 2);
    if (_brushColor != null && _penColor != null) {
      graphics.fillAndStrokePath(close: true);
    } else if (_brushColor != null) {
      graphics.fillPath();
    } else {
      graphics.strokePath(close: true);
    }
  }

  void _drawFoldIcon(double x, double y, double w, double h) {
    const color = PdfColor(0.502, 0.502, 0.502);
    final inset = w / 6;
    final left = x + inset, top = y + inset;
    final right = x + w - inset, bottom = y + h - inset;
    final innerW = right - left, innerH = bottom - top;
    graphics..setStrokeColor(color)..setLineWidth(0)
      ..drawRect(left, top, innerW, innerH)..strokePath()
      ..drawLine(left + innerW / 4, top + innerH / 2,
          right - innerW / 4, top + innerH / 2)..strokePath()
      ..drawLine(left + innerW / 2, top + innerH / 4,
          left + innerW / 2, bottom - innerH / 4)..strokePath();
  }

  void _drawImage(int index, double x, double y, double w, double h) {
    final image = _images.putIfAbsent(index, () {
      try {
        return PdfImage.file(document,
            bytes: Sheet.image(index),
            orientation: PdfImageOrientation.topLeft);
      } catch (error) {
        throw FormatException('Could not decode embedded image ' +
            index.toString() + ': ' + error.toString());
      }
    });
    // PdfImage uses bottom-left coordinates. Draw outside the y-flipped
    // screen transform, keeping the image's original top-left orientation.
    graphics.restoreContext();
    graphics.saveContext();
    final scale = _logicalToPdf * pageScale;
    graphics.drawImage(image, x * scale * _scaleX,
        pageHeight - (y + h) * scale * _scaleY,
        w * scale * _scaleX, h * scale * _scaleY);
    graphics.restoreContext();
    graphics..saveContext()..setTransform(_screenTransform());
  }

  void _drawBend(double x, double y, bool up) {
    const color = PdfColor(0.502, 0.502, 0.502);
    final start = ui.Offset(x, up ? y + 8 : y);
    final control = ui.Offset(x, y + 4), end = ui.Offset(x + 4, y + 4);
    final c1 = start + (control - start) * (2 / 3);
    final c2 = end + (control - end) * (2 / 3);
    graphics..setStrokeColor(color)..setLineWidth(0)
      ..moveTo(start.dx, start.dy)
      ..curveTo(c1.dx, c1.dy, c2.dx, c2.dy, end.dx, end.dy)
      ..lineTo(x + 8, y + 4)..strokePath();
  }

  void _drawText(double x, double y, String text, int codePointLength) {
    final painter = TextPainter(
      text: TextSpan(
        text: text,
        style: fontStyle(_fontSize, _fontStyle, tsColor(_textColor)),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    final logicalFontHeight = _fontSize * 4.0 / 3.0;
    if (logicalFontHeight * math.max(_scaleX, _scaleY) < 1.5) {
      graphics
        ..saveContext()
        ..setGraphicState(PdfGraphicState(fillOpacity: 90 / 255))
        ..setFillColor(_color(_textColor))
        ..drawRect(x, y + logicalFontHeight * 0.3,
            codePointLength * logicalFontHeight * 0.5, logicalFontHeight * 0.5)
        ..fillPath()
        ..restoreContext();
      return;
    }
    final font = fonts.select(_fontStyle, text);
    final fontSize = _fontSize * 4.0 / 3.0;
    final pdfAdvance = font.stringMetrics(text).advanceWidth * fontSize;
    final horizontalScale = pdfAdvance > 0
        ? (painter.width / pdfAdvance).clamp(0.5, 2.0).toDouble()
        : 1.0;
    final baseline = painter.computeDistanceToActualBaseline(TextBaseline.alphabetic);
    final screenScale = _logicalToPdf * pageScale;
    final textTransform = Matrix4.identity()
      ..setEntry(0, 0, screenScale * _scaleX)
      ..setEntry(1, 1, screenScale * _scaleY)
      ..setEntry(1, 3, pageHeight - (y + baseline) * screenScale * _scaleY);

    // setTransform() appends a PDF cm operation; it does not replace the
    // current CTM. Pop the screen transform first, draw the text in its own
    // top-left-to-PDF transform, then restore the screen transform.
    graphics.restoreContext();
    graphics.saveContext();
    graphics..setTransform(textTransform)
      ..setFillColor(_color(_textColor))
      ..drawString(font, fontSize, text, x, 0,
          scale: horizontalScale, mode: PdfTextRenderingMode.fill);
    graphics.restoreContext();
    graphics.saveContext();
    graphics.setTransform(_screenTransform());

    final decoration = _fontStyle & (styleUnderline | styleStrikethru);
    if (decoration == 0 || painter.width <= 0) return;
    graphics..setStrokeColor(_color(_textColor))
      ..setLineWidth(math.max(0.65, fontSize / 16));
    if (_fontStyle & styleUnderline != 0) {
      final lineY = y + baseline + fontSize * 0.08;
      graphics..drawLine(x, lineY, x + painter.width, lineY)..strokePath();
    }
    if (_fontStyle & styleStrikethru != 0) {
      final lineY = y + baseline - fontSize * 0.32;
      graphics..drawLine(x, lineY, x + painter.width, lineY)..strokePath();
    }
  }
}
