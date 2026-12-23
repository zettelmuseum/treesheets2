# TreeSheets Android – ARM64

Ziel: APK für Android mit öffentlichem Ordner `Documents/treesheets`, nativen Text-Exporten, PNG-Bildexport mit einstellbarer Auflösung und vektorbasierter PDF-Ausgabe aus dem originalen TreeSheets-Zeichenoperationsstrom.

## Build

Der Workflow [Android](.github/workflows/android.yml) lädt den offiziellen TreeSheets-Quellcode von https://github.com/aardappel/treesheets, fest auf Commit `a35f9e32b5be5c1c21b64195dd7a5b7c29a0f972` gesetzt. Die Submodule werden rekursiv geladen. Die offizielle Flutter-App wird mit `flutter build apk --release --target-platform android-arm64` gebaut. Das APK liegt nach erfolgreichem Lauf im Actions-Artefakt `treesheets-arm64`.

Die Android-Anpassungen werden durch `scripts/patch_android.py` und `scripts/export_patch.py` auf einen frischen Upstream-Checkout angewendet. Die Originalquellen bleiben unverändert im Upstream.

## Änderungen

- Android: Standardordner `/storage/emulated/0/Documents/treesheets` statt privatem App-Verzeichnis; Android 11+ benötigt die Sonderberechtigung „Zugriff auf alle Dateien“.
- Text-Export: XML, HTML-Varianten, eingerückter Text, CSV und TSV; HTML mit Bildern erzeugt zusätzliche Bilddateien.
- PNG-Export: Flutter-Zeichenpfad, Auflösung 50 %, 100 %, 200 % oder 400 %, maximal 8192 Pixel pro Seite und 16 Megapixel insgesamt.
- PDF-Export: liest denselben `Sheet.render()`-Operationsstrom wie `SheetPainter` und setzt jede Operation als PDF-Grafikoperation um. Linien, Polygone, Rechtecke, Rundungen, Ellipsen und Bézier-Verbindungen bleiben echte Vektoren; Texte werden mit eingebetteten Android-Systemschriften als PDF-Text ausgegeben; Zellbilder werden als einzelne PNG-/JPEG-Bildobjekte eingebettet. Die Zeichenreihenfolge, Farben, Koordinaten, Strichbreiten und Skalierungsoperationen folgen dem Flutter-Painter. Text verwendet dieselben Android-TTF-Schriften; seine Position und gemessene Breite werden aus Flutter-TextPainter übernommen. Die finale Glyphenrasterung und einzelne typografische Details können sich dennoch je nach PDF-Viewer von Skia unterscheiden. Die Seite wird proportional auf die PDF-Grenze von 14.400 pt begrenzt. Es wird kein Screenshot und kein gerastertes Gesamtbild erzeugt.
- Vorhandene Zieldateien erfordern eine Bestätigung. Nur Android ARM64 wird als APK gebaut.

## Versionierung

- `v1`: Stand vor PNG-Export.
- `v2`: gesicherter Stand mit PNG-Export vor PDF-Arbeiten.
- PDF-Änderungen werden auf `main` entwickelt.

## Testplan

1. Actions-Build ausführen und APK installieren.
2. PDF mit Text, allen Formtypen, mehreren Farben, skalierten Unterrastern sowie eingebetteten PNG-/JPEG-Bildern exportieren.
3. Prüfen, dass Text auswählbar bleibt und Formen beim Zoomen scharf bleiben.
4. Gerätetest auf ARM64 und Android 14.
