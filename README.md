# TreeSheets Android – ARM64

Dieses Repository enthält die Android-spezifische Anpassung der offiziellen TreeSheets-App. Es ist kein eigenständiger Fork des vollständigen Desktop-Projekts: Der Build lädt den festgelegten offiziellen Quellstand und wendet darauf reproduzierbare Patches für Android, Exporte, XML-Import und Lobster an.

**Zielplattform:** Android, ausschließlich `arm64-v8a` (ARM64).  
**Upstream-Basis:** [aardappel/treesheets](https://github.com/aardappel/treesheets), Commit `a35f9e32b5be5c1c21b64195dd7a5b7c29a0f972).  
**Öffentlicher Dokumentordner auf Android:** `/storage/emulated/0/Documents/treesheets).

> Die folgenden Angaben beschreiben den Quellcode und die Build-Konfiguration. Sie sind keine Behauptung, dass jede Funktion auf jedem Android-Gerät bereits manuell im laufenden APK getestet wurde. Insbesondere PDF-Typografie, XML-Kompatibilität mit beliebigen Dateien und die Dark-Mode-Wiedergabe sollten auf dem Gerät geprüft werden.

## 1. Grundprinzip und Abweichung vom Original

Der offizielle Upstream-Quellcode wird im Build unverändert ausgecheckt. Die Android-Anpassungen liegen separat in diesem Repository unter `scripts/` und werden während des Workflows auf den Checkout angewendet. Dadurch bleiben die Änderungen nachvollziehbar und müssen nicht als unübersichtlicher, dauerhaft veränderter Upstream-Quellbaum gepflegt werden.

Die Anpassungen betreffen hauptsächlich:

- Android-Dateisystemzugriff und Dokumentverwaltung;
- Android-Menüs und Dateiauswahl;
- zusätzliche Text-, HTML-, PNG- und PDF-Exportwege;
- XML-Import mit dem originalen TreeSheets-Parser;
- Einbettung der Lobster-Laufzeit in den nativen TreeSheets-Core und deren Flutter-Oberfläche;
- optionales Dark Theme für die Anzeige;
- ARM64-only-Paketierung und einen auf die Android-APK begrenzten CI-Build.

Die ursprünglichen TreeSheets-Dokumentdaten und das zugrunde liegende Zell-/Rastermodell werden weiterhin vom TreeSheets-Core verwaltet. Die zusätzlichen Funktionen greifen, soweit möglich, auf dessen vorhandene Export-, Import- und Zeichenlogik zurück.

## 2. Android-Ziel und Paketierung

### 2.1 Nur ARM64

Der Android-Gradle-Build setzt den NDK-ABI-Filter auf `arm64-v8a`. Zusätzlich werden native Bibliotheken für `armeabi-v7a`, `x86` und `x86_64` explizit aus dem APK-Packaging ausgeschlossen. Das ist nötig, weil native CMake-Abhängigkeiten andernfalls weitere ABIs in das Flutter-APK einbringen könnten, obwohl Flutter mit `--target-platform android-arm64` gestartet wird.

Der Workflow erzeugt ausschließlich die Android-Release-APK. Es werden in diesem Repository-Workflow keine Desktop-, Browser-, Web- oder sonstigen Plattform-Builds erzeugt.

### 2.2 Android-Dateiberechtigung

Die App verwendet für ihre Dokumente einen gemeinsamen, für den Nutzer sichtbaren Ordner. Dafür wird unter Android 11 und neuer die Android-Sonderberechtigung **„Zugriff auf alle Dateien“** (`MANAGE_EXTERNAL_STORAGE`) verwendet. Die App prüft den Zugriff und kann die entsprechende Android-Einstellungsseite öffnen.

Diese Berechtigung ist eine bewusste technische Entscheidung für die direkte Arbeit mit einem normalen Verzeichnis und vielen Dateien. Ohne erteilten Zugriff können Dateioperationen fehlschlagen. Es gibt keinen stillen Rückfall auf einen privaten App-Speicher.

## 3. Dokumente und Dateiverwaltung

### 3.1 Ein gemeinsamer externer Ordner

Unter Android ist der von der App verwendete Ordner fest:

```text
/storage/emulated/0/Documents/treesheets
```

Dort liegen TreeSheets-Dokumente, importierte und neu angelegte Lobster-Skripte sowie die von der App erzeugten Exportdateien. Der Ordner wird bei Bedarf angelegt.

Das Android-Verhalten unterscheidet sich damit vom ursprünglichen Flutter-Verhalten, das den allgemeinen App-Dokumentordner über `getApplicationDocumentsDirectory()` verwendet. Die App soll ihre Arbeitsdateien nicht auf mehrere schwer auffindbare Speicherorte verteilen.

**Wichtig bei einem Wechsel von einer älteren APK:** Bereits im privaten App-Speicher vorhandene Dateien werden nicht automatisch migriert. Solche Dateien müssen bei Bedarf einmalig mit einem Dateimanager nach `Documents/treesheets` kopiert werden.

### 3.2 Öffnen von .cts-Dokumenten

Die Öffnen-Oberfläche wurde geändert, damit ein Ordner mit vielen Dokumenten nicht jedes Mal als lange, unübersichtliche Liste erscheint:

- Das Hauptmenü zeigt höchstens fünf zuletzt verwendete Dokumente.
- Der Eintrag **„Alle Dokumente…“** öffnet die vollständige Dokumentliste.
- Die vollständige Liste wird aus dem gemeinsamen TreeSheets-Ordner gelesen.
- Die Dateinamen werden alphabetisch sortiert und können über ein Suchfeld gefiltert werden.
- Die Endung `.cts` wird ohne Beachtung der Groß-/Kleinschreibung erkannt.
- Die zuletzt geöffneten bzw. gespeicherten Dateinamen werden in `.treesheets-recent` im selben Ordner abgelegt. Es werden bis zu 30 Namen gespeichert; die Oberfläche zeigt davon die fünf neuesten.
- Der native Android-Dateiauswahldialog für beliebige TreeSheets-Dokumente wurde entfernt. Die Auswahl von `.cts`-Dokumenten erfolgt innerhalb des festgelegten Ordners.

Der Öffnen-/Speichern-Code prüft zusätzlich, dass Android-Dokumentpfade innerhalb des vorgesehenen TreeSheets-Verzeichnisses liegen. Speichern und „Speichern unter“ sollen nicht versehentlich wieder Dateien in einem privaten oder beliebigen anderen App-Verzeichnis erzeugen.

### 3.3 Lobster-Dateien und andere Eingaben

Für das Auswählen eines Lobster-Skripts bleibt der Android-Systemdialog erhalten. Ein ausgewähltes `.lobster`-Dokument wird jedoch zunächst in den gemeinsamen TreeSheets-Ordner importiert. Das Bearbeiten und Ausführen erfolgt anschließend mit dieser lokalen Kopie. Bei gleichem Dateinamen wird vor dem Ersetzen nachgefragt.

XML-Dateien können über den System-Dateidialog als Importquelle ausgewählt werden. Der importierte Inhalt wird als neues TreeSheets-Dokument in der App geöffnet; das Quelldokument wird dadurch nicht als TreeSheets-Datei überschrieben.

## 4. Exportfunktionen

### 4.1 Text- und strukturierte Exporte

Die Android-Core-Schnittstelle erhält Zugriff auf die vorhandene Exportfunktion des originalen TreeSheets-`Sheet`-Objekts. Der Exporter aus dem Desktop-Core wird in den headless Android-Core übernommen und für die mobile C-ABI erreichbar gemacht.

Die unterstützten Formate sind:

| Format | Verhalten |
|---|---|
| XML | TreeSheets-XML-Export |
| HTML | HTML-Export |
| HTML mit Bilddateien | HTML plus separate Bilddateien |
| HTML mit eingebetteten Bildern | HTML mit eingebetteten Bilddaten |
| HTML-Bullets | Listen-/Bullet-Variante des HTML-Exports |
| HTML-Outline | Outline-Variante des HTML-Exports |
| TXT | eingerückter Text |
| CSV | kommagetrennte Tabellenwerte |
| TSV | tabulatorgetrennte Tabellenwerte |

Die HTML-Varianten verwenden die vorhandenen TreeSheets-Exportmodi. Beim HTML-Export mit separaten Bildern entstehen zusätzliche Bilddateien; die Variante mit eingebetteten Bildern ist für ein einzelnes, selbstständiges HTML-Dokument gedacht.

### 4.2 PNG-Export

Der PNG-Export zeichnet das Dokument über den Flutter-Zeichenpfad der App. Er erzeugt kein Bildschirmfoto der gerade sichtbaren Ansicht, sondern rendert den Dokument-Zeichenoperationsstrom in eine Bilddatei.

Angebotene Skalierungen:

- 50 %;
- 100 %;
- 200 %;
- 400 %.

Die Auswahlmöglichkeiten werden anhand der Dokumentabmessungen begrenzt. Der Export lässt keine Bildseite über 8192 Pixel Kantenlänge und keine Gesamtfläche über 16 Megapixel zu. Dadurch werden übermäßig große Speicheranforderungen auf Mobilgeräten vermieden. Ist eine gewählte Größe für das Dokument nicht zulässig, wird sie nicht angeboten.

### 4.3 PDF-Export: vektorbasierte Umsetzung

Der PDF-Export ist eine zusätzliche Dart-Implementierung in `scripts/pdf_export.dart`. Er verwendet denselben `Sheet.render()`-Operationsstrom, den auch der Bildschirm-Painter verarbeitet. Das Dokument wird nicht zuerst als vollständiges Bitmap gerastert und anschließend als Bild in ein PDF gelegt.

Die Implementierung interpretiert die Zeichenoperationen und setzt sie in PDF-Grafikoperationen um:

- Linien und Polylinien;
- gefüllte und/oder umrandete Polygone;
- Rechtecke und abgerundete Rechtecke;
- Ellipsen;
- Bézier-Verbindungen;
- Zellbilder als separate eingebettete PDF-Bildobjekte;
- Text als PDF-Text mit eingebetteten Schriftdateien;
- Skalierungsoperationen aus dem TreeSheets-Zeichenstrom.

Die Zeichenreihenfolge, Farben, Koordinaten, Strichbreiten und Skalierungszustände werden aus dem Operationsstrom übernommen. Zellbilder werden vorab geladen und in das PDF eingebettet. Für Text werden Flutter-Textmessungen zur Positionierung und Breitenanpassung herangezogen. Die App bündelt Roboto-Regular, Bold, Italic und Bold-Italic sowie Roboto Mono; dieselben Schriftdateien stehen dem Flutter-Renderer und dem PDF-Export zur Verfügung.

Die PDF-Seitengröße wird proportional begrenzt, damit keine PDF-Seite die Grenze von 14.400 pt überschreitet. Fehlerhafte oder abgeschnittene Zeichenoperationsdaten führen zu einem Exportfehler statt zu einem unkontrollierten Zugriff außerhalb des Operationsstroms.

**Abweichung und Grenze gegenüber der Bildschirmanzeige:** Vektorformen bleiben im PDF skalierbar. Text wird als PDF-Text ausgegeben, aber die finale Glyphenrasterung hängt vom PDF-Viewer ab. Deshalb ist keine pixelidentische Übereinstimmung mit Skia auf jedem Gerät/Viewer garantiert. Auch die verwendeten Android-/Flutter-Schriftdateien können sich in Details von den Desktop-Schriften unterscheiden.

### 4.4 Überschreiben vorhandener Dateien

Bei den ergänzten Exportdialogen wird ein Dateiname abgefragt. Wenn die Zieldatei bereits existiert, muss das Ersetzen bestätigt werden. Der Nutzer kann den Vorgang abbrechen. Die Exporte werden im Android-TreeSheets-Ordner abgelegt.

## 5. XML-Import

Der Android-Core war ursprünglich headless und enthielt den XML-Importer der Desktop-Anwendung nicht in der für die App benötigten Form. Der Import wurde ergänzt, indem die ursprüngliche TreeSheets-XML-Parserlogik in den Core-Port übernommen und über eine zusätzliche C-ABI-Funktion für Dart/Flutter erreichbar gemacht wurde.

Dafür wird wxWidgets weiterhin ohne GUI gebaut. Aktiviert werden nur die XML-Unterstützung und die eingebaute Expat-Implementierung; `wx/xml` wird zusätzlich mit dem TreeSheets-Core verknüpft. Es wird dadurch kein wxWidgets-Fenster- oder Desktop-GUI-System in die Android-App eingeführt.

Der Importer übernimmt unter anderem:

- verschachtelte Zellen und Raster;
- Zelltexte und Rich-Text-Runs;
- Textformatierungsbits und relative Textgrößen;
- Vordergrund- und Hintergrundfarben;
- Zelltypen, Notizen und Formeln;
- horizontale und vertikale Ausrichtung;
- Rastereinstellungen wie Faltung, Rahmenfarbe und äußeren Abstand;
- die vom Originalparser vorgesehene Begrenzung der Verschachtelungstiefe.

Zwei Importvarianten sind über das Menü erreichbar und orientieren sich an den Desktop-Aktionen:

1. **Import XML…** – normaler TreeSheets-XML-Import;
2. **Import XML (including attributes)…** – Import einschließlich XML-Attributen als zusätzliche Inhalte, entsprechend dem alternativen Original-Importmodus.

Die XML-Datei wird über einen Dateiauswahldialog gewählt. Der Parser lädt die Datei und erzeugt daraus ein neues TreeSheets-Core-Dokument. Dies ist ein Import, kein bloßes Umbenennen der Datei in `.cts`.

## 6. Lobster-Scripting direkt in der App

### 6.1 Laufzeitarchitektur

Lobster ist direkt in die native TreeSheets-Core-Bibliothek eingebunden. Die Flutter-App kommuniziert mit der Laufzeit über FFI im selben Prozess.

Es gibt in dieser Android-Integration:

- keinen Scripting-Server;
- keinen separaten Lobster-Prozess;
- keine Socket- oder Agent-Schnittstelle;
- keine externe Termux-Installation.

Die Laufzeit verwendet Lobster `v2026.9`, passend zur offiziellen TreeSheets-Konfiguration. Die Standardmodule werden in die native Bibliothek eingebettet, sodass `import std` keine separate Modulinstallation benötigt. Die Android-Anpassung entfernt die SDL-Abhängigkeit des Lobster-Android-Plattformcodes, da die Flutter-App die Speicherpfade und die App-Integration bereitstellt. Für zur Laufzeit ausgeführte Skripte wird der Lobster-JIT/TinyCC-Pfad aktiviert.

Die native C-ABI stellt die benötigten Funktionen für die Flutter-Seite bereit. Der mobile Adapter bildet die TreeSheets-Scripting-API auf den Core ab und übergibt das aktuell geöffnete Dokument sowie den Ausgabeordner.

### 6.2 Menü, Beispiele und Skriptauswahl

Das Lobster-Menü enthält Funktionen zum Ausführen, Erstellen und Bearbeiten von Skripten sowie die offiziellen Beispielskripte:

- `Statistics.lobster`;
- `Export JSON.lobster`.

Eigene Skripte können über den Android-Dateiauswahldialog ausgewählt werden. Die ausgewählte Datei wird in `Documents/treesheets` kopiert. Ein vorhandenes Skript gleichen Namens wird nur nach Bestätigung ersetzt. Neue Skripte werden direkt im gemeinsamen Ordner erstellt.

### 6.3 Integrierter Skripteditor

Die App enthält einen einfachen Editor für `.lobster`-Dateien mit:

- Zeilennummern;
- synchronisiertem Scrollen zwischen Zeilennummern und Text;
- Bearbeitung des Skripttextes;
- Run-Schaltfläche;
- Anzeige von Laufzeitfehlern bzw. Statusmeldungen.

Der Editor arbeitet mit der im TreeSheets-Ordner gespeicherten Skriptdatei. Damit werden importierte Skripte nicht nur temporär geöffnet.

### 6.4 Dateiausgaben von Skripten

Skripte, die über die TreeSheets-API einen Dateinamen vom Benutzer anfordern, erhalten einen Flutter-Dateinamendialog. Die App fragt einen Namen statt eines beliebigen Pfades ab und legt die Ausgabe im gemeinsamen TreeSheets-Ordner ab. Für vorhandene Zieldateien wird eine Ersetzungsbestätigung angezeigt. Bei JSON-Ausgaben wird die Endung `.json` ergänzt, falls sie fehlt.

### 6.5 Offizielle Beispieltests

Die App enthält einen Testlauf für die beiden offiziellen Beispiele. Er erstellt ein temporäres TreeSheets-Dokument, führt `Statistics.lobster` aus und kontrolliert die erwarteten Statistikbestandteile. Anschließend wird `Export JSON.lobster` ausgeführt und die erzeugte JSON-Datei auf den erwarteten Zellinhalt geprüft. Die temporäre Testdatei wird danach entfernt.

Dieser Testcode ist eine gezielte Funktionsprüfung der integrierten Laufzeit und der Beispiele. Er ersetzt keine vollständige Prüfung beliebiger Lobster-Skripte.

## 7. Optionaler Dark Mode – nur für die Anzeige

Die Android-App besitzt einen optionalen Dark-Mode-Schalter im Menü. Die Einstellung wird nativ in den Android-SharedPreferences unter dem Schlüssel `dark_mode` gespeichert und beim nächsten Start wieder eingelesen.

Die Oberfläche verwendet dafür ein helles und ein dunkles Flutter-`ThemeData`. Zusätzlich erhält der TreeSheets-Sheet-Painter einen Anzeigemodus: Die aus dem Dokument gelesenen Farben werden für die Bildschirmdarstellung über eine HSL-Lichtwertumkehr angepasst. Der Painter berücksichtigt den Modus beim Neuzeichnen; auch der Textfarben-Cache verwendet den tatsächlich dargestellten Farbwert.

**Wichtig:** Der Dark Mode verändert nicht die gespeicherten Zellfarben und nicht die Exportdaten. PNG- und PDF-Export verwenden weiterhin die Originalfarben des Dokuments; auch die Text-/HTML-Exporte werden nicht durch die Anzeigeeinstellung umgefärbt. Der Dark Mode ist damit eine Darstellungsoption, keine Dokumentkonvertierung.

Die Preference wird vor `runApp()` geladen. Dafür wird zuerst `WidgetsFlutterBinding.ensureInitialized()` aufgerufen. Das Speichern der Einstellung verwendet auf Android einen synchronen `SharedPreferences.commit()`-Aufruf, damit das erfolgreiche Zurückschreiben bestätigt werden kann.

## 8. Build und Patch-Reihenfolge

Der Workflow liegt in [`.github/workflows/android.yml`](.github/workflows/android.yml).

Der Ablauf ist:

1. Repository auschecken.
2. Flutter Stable und Java 21 (Temurin) einrichten.
3. Offizielles TreeSheets-Repository klonen.
4. Den oben angegebenen Upstream-Commit auschecken und Submodule rekursiv initialisieren.
5. `scripts/patch_android.py` ausführen.
6. Den Android-Release-Build mit `flutter build apk --release --target-platform android-arm64` erstellen.
7. Die APK als Actions-Artefakt `treesheets2-android-arm64` hochladen.

`patch_android.py` wendet die Android-, Storage-, Theme-, PNG- und PDF-Anpassungen an. Es führt anschließend die ergänzenden Patch-Skripte aus:

- `export_patch.py` – originale Text-/HTML-Exportfunktionen im Core verfügbar machen;
- `lobster_core_patch.py` – native Lobster-Laufzeit, mobile API, Menü, Editor und Beispieltests integrieren;
- `xml_import_patch.py` – XML-Parser, FFI-Funktion und Import-Menü ergänzen.

`pdf_export.dart` wird in den Flutter-Quellbaum kopiert. Die Skripte prüfen bei vielen Quelländerungen, dass die erwartete Upstream-Stelle genau einmal vorkommt. Ändert sich der festgelegte Upstream-Code, soll der Patch deshalb bewusst fehlschlagen, statt stillschweigend an einer falschen Stelle weiterzuarbeiten.

Der Workflow verwendet eine Concurrency-Gruppe, damit mehrere schnelle Commits nicht parallel mehrere vollständige NDK-Builds starten. Der Build-Cache von Flutter wird genutzt.

## 9. Versionierung und Rücksprung

- **Branch `r1`:** Sicherungsstand vor der Dark-Mode-Erweiterung; enthält den bis dahin integrierten Android-Funktionsstand.
- **`main`:** Weiterentwicklung einschließlich des optionalen Dark Mode und seiner Persistenzkorrektur.

Der Branch `r1` ist ein Rücksprungpunkt, kein eigener APK-Build und kein Versionsversprechen für ein veröffentlichtes Release.

## 10. Prüfstatus und bekannte Grenzen

Der Quellcode enthält Build- und Laufzeitprüfungen für Teilbereiche, aber nicht jede Eigenschaft ist damit vollständig nachgewiesen. Vor einer Veröffentlichung sollten mindestens folgende Punkte auf einem ARM64-Gerät mit der tatsächlich gebauten APK geprüft werden:

1. Zugriff auf `Documents/treesheets` nach Erteilen der Android-Sonderberechtigung;
2. Öffnen, Speichern, „Speichern unter“, Verlauf und Suche mit vielen `.cts`-Dateien;
3. Import eines repräsentativen TreeSheets-XML-Dokuments in beiden Importmodi;
4. HTML-Export mit eingebetteten Bildern und HTML-Export mit separaten Bilddateien;
5. PNG-Export in mehreren Auflösungen und bei großen Dokumenten;
6. PDF-Export mit Text, Rich Text, allen unterstützten Formen, Skalierungen und eingebetteten Bildern; Prüfung von Textauswahl und Vektorschärfe in mehreren PDF-Viewern;
7. Lobster-Editor, Ausführung eigener Skripte, Dateiausgabe und beide offiziellen Beispielskripte;
8. Dark Mode ein- und ausschalten, App vollständig beenden und neu starten; prüfen, dass die Einstellung erhalten bleibt und PNG/PDF weiterhin die Originalfarben verwenden.

Für den PDF-Export ist eine visuelle Gegenüberstellung mit der Bildschirmdarstellung sinnvoll. Ein pixelweiser Vergleich ist wegen unterschiedlicher Rasterung und Schrift-Rendering nicht das alleinige Qualitätskriterium. Entscheidend sind korrekte Geometrie, Reihenfolge, Farben, Textinhalte, Bildorientierung und Skalierung.

---

## Änderungsübersicht gegenüber dem offiziellen TreeSheets-Quellstand

| Bereich | Offizieller Ausgangspunkt | Android-Erweiterung in diesem Repository |
|---|---|---|
| Plattform | Mehrere Upstream-Plattformen | CI-Ziel auf Android ARM64-APK beschränkt |
| Native ABIs | Upstream-/Toolchain-Packaging | APK enthält nur `arm64-v8a` |
| Dokumentpfad | App-Dokumentverzeichnis im Flutter-Frontend | Gemeinsamer Ordner `Documents/treesheets` |
| Öffnen | Standard-Dateiauswahl/Dateiliste | fünf letzte Dateien plus durchsuchbare Gesamtliste |
| Verlauf | kein hier beschriebener Android-Ordnerindex | `.treesheets-recent` im Dokumentordner |
| Export | Upstream-Core-Text-/HTML-Export | per FFI im Android-Frontend nutzbar gemacht |
| PNG | kein hier beschriebener Android-Auflösungsdialog | 50/100/200/400 %, Größenlimits |
| PDF | kein entsprechender Android-Vektor-PDF-Pfad | Interpretation des originalen Zeichenoperationsstroms als PDF-Vektoren/Text/Bilder |
| XML-Import | Desktop-Importer, nicht in diesem headless Android-Pfad aktiviert | originaler Parser im wxBase-Core plus FFI und zwei Importmodi |
| Lobster | Upstream-Integration nicht als diese Flutter-In-App-Laufzeit | eingebettete native Laufzeit, FFI, mobiler API-Adapter, Editor und Tests |
| Dark Mode | keine hier beschriebene persistente Android-Anzeigeoption | persistente UI-/Sheet-Anzeigeumfärbung ohne Änderung der Exportfarben |

## Lizenz und Herkunft

TreeSheets und seine Drittkomponenten behalten ihre jeweiligen Upstream-Lizenzen. Die Build-Patches und zusätzlichen Android-Dateien sind in diesem Repository dokumentiert; die Lizenzbedingungen der eingebundenen Komponenten, insbesondere Lobster, wxWidgets/Expat, Flutter-Abhängigkeiten und gebündelten Schriftdateien, sind zusätzlich zu beachten.
