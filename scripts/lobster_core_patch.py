#!/usr/bin/env python3
"""Add the in-process Lobster runtime to TreeSheets' non-GUI mobile core."""
from pathlib import Path
import re
import shutil
import sys

root = Path(sys.argv[1])

def replace(path, old, new):
    file = root / path
    source = file.read_text()
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected one occurrence in {file}: {old!r}; found {count}")
    file.write_text(source.replace(old, new))

def write(path, content):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)

replace("CMakeLists.txt",
"""target_link_libraries(TreeSheetsCore PRIVATE wx::base monocypher unibreak)""",
"""target_link_libraries(TreeSheetsCore PRIVATE wx::base monocypher unibreak)

if(ENABLE_LOBSTER)
    include(cmake/LobsterCore.cmake)
endif()""")

core_test_anchor = """    if(NOT APPLE AND NOT MSVC AND NOT EMSCRIPTEN)
        target_link_options(TreeSheetsCore PRIVATE -Wl,--exclude-libs,ALL)
    endif()
    return()
endif()"""
core_test_replacement = """    if(NOT APPLE AND NOT MSVC AND NOT EMSCRIPTEN)
        target_link_options(TreeSheetsCore PRIVATE -Wl,--exclude-libs,ALL)
    endif()

    if(ENABLE_LOBSTER AND NOT ANDROID AND NOT IOS AND NOT EMSCRIPTEN)
        include(CTest)
        if(BUILD_TESTING)
            add_executable(treesheets_lobster_smoke tests/lobster_core_smoke.cpp)
            target_link_libraries(treesheets_lobster_smoke PRIVATE TreeSheetsCore)
            add_test(NAME treesheets_lobster_smoke
                COMMAND treesheets_lobster_smoke
                    "${CMAKE_CURRENT_SOURCE_DIR}/TS/scripts/Statistics.lobster"
                    "${CMAKE_CURRENT_SOURCE_DIR}/TS/scripts/Export JSON.lobster"
                    "${CMAKE_CURRENT_BINARY_DIR}/lobster-export-test.json"
                    "${CMAKE_CURRENT_SOURCE_DIR}/TS/scripts")
        endif()
    endif()
    return()
endif()"""
replace("CMakeLists.txt", core_test_anchor, core_test_replacement)

write("cmake/LobsterCore.cmake", """# In-process Lobster scripting for TreeSheetsCore (Flutter/mobile frontend).
# Keep the Lobster revision and engine configuration in sync with cmake/Lobster.cmake.
FetchContent_Declare(
    lobster
    URL https://github.com/aardappel/lobster/archive/refs/tags/v2026.9.tar.gz
    URL_HASH SHA256=4f1de38fb65faf654092c407b2420411a6bfae0cdce186a97844e5f200a399ac
)
FetchContent_MakeAvailable(lobster)

add_library(lobster STATIC
    ${lobster_SOURCE_DIR}/dev/external/flatbuffers/src/idl_gen_text.cpp
    ${lobster_SOURCE_DIR}/dev/external/flatbuffers/src/idl_parser.cpp
    ${lobster_SOURCE_DIR}/dev/external/flatbuffers/src/util.cpp
    ${lobster_SOURCE_DIR}/dev/src/builtindoc.cpp
    ${lobster_SOURCE_DIR}/dev/src/builtins.cpp
    ${lobster_SOURCE_DIR}/dev/src/compiler.cpp
    ${lobster_SOURCE_DIR}/dev/src/file.cpp
    ${lobster_SOURCE_DIR}/dev/src/tcp.cpp
    ${lobster_SOURCE_DIR}/dev/src/pakfile.cpp
    ${lobster_SOURCE_DIR}/dev/src/lobsterreader.cpp
    ${lobster_SOURCE_DIR}/dev/src/platform.cpp
    ${lobster_SOURCE_DIR}/dev/src/simplex.cpp
    ${lobster_SOURCE_DIR}/dev/src/vm.cpp
    ${lobster_SOURCE_DIR}/dev/src/vmdata.cpp
    ${lobster_SOURCE_DIR}/dev/src/tccbind.cpp
    ${lobster_SOURCE_DIR}/dev/external/libtcc/libtcc.c)
if(MSVC)
    target_sources(lobster PRIVATE
        ${lobster_SOURCE_DIR}/dev/include/StackWalker/StackWalker.cpp
        ${lobster_SOURCE_DIR}/dev/include/StackWalker/StackWalkerHelpers.cpp)
endif()
target_include_directories(lobster PUBLIC
    ${lobster_SOURCE_DIR}/dev/src
    ${lobster_SOURCE_DIR}/dev/include
    ${lobster_SOURCE_DIR}/dev/external
    ${lobster_SOURCE_DIR}/dev/external/libtcc)
target_compile_definitions(lobster PRIVATE "LOBSTER_ENGINE=0")

add_library(lobster-impl STATIC src/lobster_impl.cpp)
target_link_libraries(lobster-impl PUBLIC lobster)

target_link_libraries(TreeSheetsCore PRIVATE lobster-impl)
target_compile_definitions(TreeSheetsCore PRIVATE "ENABLE_LOBSTER=1")
treesheets_embed_files(TreeSheetsCore lobster "${lobster_SOURCE_DIR}"
    modules/std.lobster modules/stdtype.lobster modules/vec.lobster modules/color.lobster)
""")

replace("src/main.cpp",
"""#if defined(ENABLE_LOBSTER) && (defined(wxHAS_UNIX_DOMAIN_SOCKETS) || defined(__WXMSW__))""",
"""#if wxUSE_GUI && defined(ENABLE_LOBSTER) && (defined(wxHAS_UNIX_DOMAIN_SOCKETS) || defined(__WXMSW__))""")
replace("src/main.cpp",
'''    #ifdef ENABLE_LOBSTER
        #include "treesheets_impl.h"
    #endif''',
'''    #if defined(ENABLE_LOBSTER) && wxUSE_GUI
        #include "treesheets_impl.h"
    #endif''')
replace("src/main.cpp",
"""    #else
        #include "core.h"
    #endif
};""",
"""    #else
        #include "core.h"
        #ifdef ENABLE_LOBSTER
            #include "mobile_lobster_impl.h"
        #endif
    #endif
};""")
replace("src/main.cpp",
"""#ifdef ENABLE_LOBSTER
    treesheets::TreeSheetsScriptImpl treesheets::tssi;
#endif""",
"""#if defined(ENABLE_LOBSTER) && wxUSE_GUI
    treesheets::TreeSheetsScriptImpl treesheets::tssi;
#endif""")

interface = (root / "src/script_interface.h").read_text()
methods = re.findall(r"virtual\s+(.+?)\s+(\w+)\(([^;]*?)\)\s*=\s*0;", interface, re.S)
custom_names = {
    "GoToRoot", "GoToView", "Zoom", "HasSelection", "GoToSelection", "HasParent",
    "GoToParent", "NumChildren", "NumColumnsRows", "SelectionBox", "GoToChild",
    "GoToColumnRow", "GetText", "GetNote", "GetFormula", "SetStatusMessage",
    "GetFileNameFromUser", "GetFileName", "GetOpenFileNames", "GetVersion",
    "GetExecutablePath", "GetDataPath", "GetDocPath", "IsGrid", "IsModified",
}
stubs = []
for return_type, name, args in methods:
    if name in custom_names:
        continue
    body = "{}" if return_type.strip() == "void" else "{ return {}; }"
    stubs.append(f"    {return_type} {name}({args}) override {body}")

adapter = r'''#pragma once
// Adapter between the official TreeSheets Lobster bindings and the live mobile Core.
// No socket, subprocess, background service, or desktop wxWidgets UI is involved.

struct MobileScriptInterface final : script::ScriptInterface {
    Core *doc = nullptr;
    Cell *current = nullptr;
    std::string status;
    std::string save_path;
    std::string data_dir;

    void Attach(Core *document, const char *save, const char *directory) {
        doc = document;
        current = document ? document->root.get() : nullptr;
        status.clear();
        save_path = save ? save : "";
        data_dir = directory ? directory : "";
    }

    void GoToRoot() override { if (doc) current = doc->root.get(); }
    void GoToView() override {
        if (doc) current = doc->currentdrawroot ? doc->currentdrawroot : doc->root.get();
    }
    bool Zoom(int levels, bool fromroot) override {
        return doc && doc->Zoom(levels, fromroot);
    }
    bool HasSelection() override { return doc && doc->selected.grid != nullptr; }
    void GoToSelection() override {
        if (doc) if (auto *cell = doc->selected.GetFirst()) current = cell;
    }
    bool HasParent() override { return current && current->parent != nullptr; }
    void GoToParent() override { if (HasParent()) current = current->parent; }
    int NumChildren() override {
        return current && current->grid ? current->grid->xs * current->grid->ys : 0;
    }
    script::icoord NumColumnsRows() override {
        return current && current->grid
            ? script::icoord(current->grid->xs, current->grid->ys)
            : script::icoord(0, 0);
    }
    script::ibox SelectionBox() override {
        if (!doc || !doc->selected.grid) return {{0, 0}, {0, 0}};
        const auto &s = doc->selected;
        return {{s.x, s.y}, {s.xs, s.ys}};
    }
    void GoToChild(int n) override {
        if (current && current->grid && n >= 0 &&
            n < static_cast<int>(current->grid->cells.size())) {
            current = current->grid->cells[n].get();
        }
    }
    void GoToColumnRow(int x, int y) override {
        if (current && current->grid && x >= 0 && y >= 0 &&
            x < current->grid->xs && y < current->grid->ys) {
            current = current->grid->C(x, y).get();
        }
    }
    std::string GetText() override {
        return current ? current->text.t.utf8_string() : std::string();
    }
    std::string GetNote() override {
        return current ? current->note.utf8_string() : std::string();
    }
    std::string GetFormula() override {
        return current && current->formula ? current->formula->utf8_string() : std::string();
    }
    void SetStatusMessage(std::string_view message) override {
        status.assign(message.data(), message.size());
    }
    std::string GetFileNameFromUser(bool is_save) override {
        return is_save ? save_path : std::string();
    }
    std::string GetFileName() override {
        return doc ? doc->filename.utf8_string() : std::string();
    }
    std::vector<std::string> GetOpenFileNames() override {
        auto filename = GetFileName();
        return filename.empty() ? std::vector<std::string>() : std::vector<std::string>{filename};
    }
    std::string GetVersion() override { return "mobile-core"; }
    std::string GetExecutablePath() override { return "TreeSheets"; }
    std::string GetDataPath(std::string_view relpath) override { return JoinPath(relpath); }
    std::string GetDocPath(std::string_view relpath) override { return JoinPath(relpath); }
    bool IsGrid() override { return current && current->grid != nullptr; }
    bool IsModified() override { return doc && doc->modified; }

private:
    std::string JoinPath(std::string_view relative) const {
        if (data_dir.empty()) return std::string(relative);
        if (relative.empty()) return data_dir;
        return data_dir + "/" + std::string(relative);
    }

public:
__STUBS__
};

static int64_t MobileTreeSheetsLoader(string_view_nt absfilename, std::string *dest,
                                      int64_t start, int64_t len) {
    std::string path(absfilename.sv);
    std::ranges::replace(path, '\\', '/');
    for (const auto &file : embedded_lobster) {
        if (path.ends_with("/"s + file.name)) {
            dest->assign(reinterpret_cast<const char *>(file.data), file.size);
            return static_cast<int64_t>(file.size);
        }
    }
    size_t size = 0;
    auto *buffer = reinterpret_cast<char *>(loadfile(absfilename.c_str(), &size));
    if (buffer == nullptr) return -1;
    dest->assign(buffer, size);
    free(buffer);
    return static_cast<int64_t>(size);
}

static inline MobileScriptInterface mobile_lobster;
static inline bool mobile_lobster_initialized = false;
static inline std::string mobile_lobster_init_error;

static std::string RunMobileLobster(Core *doc, const char *filename, const char *code,
                                    const char *savepath, const char *datadir) {
    if (doc == nullptr) return "No active TreeSheets document.";
    mobile_lobster.Attach(doc, savepath, datadir);
    if (!mobile_lobster_initialized) {
        mobile_lobster_init_error = script::InitLobster(
            &mobile_lobster, mobile_lobster.data_dir.c_str(), "", false, MobileTreeSheetsLoader);
        if (!mobile_lobster_init_error.empty()) return mobile_lobster_init_error;
        mobile_lobster_initialized = true;
    }
    try {
        const std::string_view source = code && *code ? std::string_view(code) : std::string_view();
        auto error = script::RunLobster(filename ? filename : "script.lobster", source);
        doc->UpdateLayout();
        doc->ScrollIfSelectionOutOfView();
        return error;
    } catch (const std::exception &e) {
        return std::string("Internal error running Lobster: ") + e.what();
    } catch (...) {
        return "Internal error running Lobster: unknown exception.";
    }
}
'''
adapter = adapter.replace("__STUBS__", "\n".join(stubs))
write("src/mobile_lobster_impl.h", adapter)

replace("src/capi.h",
"""TS_API int ts_editing(Core *doc) { return doc->selected.TextEdit(); }

""",
"""TS_API int ts_editing(Core *doc) { return doc->selected.TextEdit(); }

#ifdef ENABLE_LOBSTER
TS_API const char *ts_run_lobster(Core *doc, const char *filename, const char *code,
                                  const char *savepath, const char *datadir) {
    static std::string error;
    error = treesheets::RunMobileLobster(doc, filename, code, savepath, datadir);
    return error.c_str();
}
TS_API const char *ts_lobster_status() {
    return treesheets::mobile_lobster.status.c_str();
}
#endif

""")

replace("mobile/android/app/build.gradle.kts",
"""arguments += listOf("-DTREESHEETS_CORE_ONLY=ON", "-DENABLE_IPO=OFF")""",
"""arguments += listOf("-DTREESHEETS_CORE_ONLY=ON", "-DENABLE_IPO=OFF", "-DENABLE_LOBSTER=ON")""")

replace("mobile/lib/core.dart",
"""var _started = false;""",
"""final _runLobster = _lib.lookupFunction<
  Pointer<Utf8> Function(Pointer, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>),
  Pointer<Utf8> Function(Pointer, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>)
>('ts_run_lobster');
final _lobsterStatus = _lib.lookupFunction<
  Pointer<Utf8> Function(),
  Pointer<Utf8> Function()
>('ts_lobster_status');

var _started = false;""")

replace("mobile/lib/core.dart",
"""  bool get editing => _editing(_doc) != 0;

  // Whether the view should scroll to the selection, after what was done since the last call.""",
"""  bool get editing => _editing(_doc) != 0;

  // Run Lobster synchronously in this process against this live document. An empty source
  // loads filename from disk; a non-empty source is compiled directly (for bundled examples).
  (String, String) runLobster(
    String filename, String source, String savePath, String dataDirectory,
  ) => using((arena) {
    final error = _runLobster(
      _doc,
      filename.toNativeUtf8(allocator: arena),
      source.toNativeUtf8(allocator: arena),
      savePath.toNativeUtf8(allocator: arena),
      dataDirectory.toNativeUtf8(allocator: arena),
    ).toDartString();
    return (error, _lobsterStatus().toDartString());
  });

  // Whether the view should scroll to the selection, after what was done since the last call.""")
 
asset_dir = root / "mobile" / "assets" / "lobster"
asset_dir.mkdir(parents=True, exist_ok=True)
for name in ("Statistics.lobster", "Export JSON.lobster"):
    source = root / "TS" / "scripts" / name
    if not source.is_file():
        raise RuntimeError(f"Official TreeSheets Lobster example missing: {source}")
    shutil.copyfile(source, asset_dir / name)

replace("mobile/pubspec.yaml",
"""  # The following line ensures that the Material Icons font is""",
"""  assets:
    - assets/lobster/

  # The following line ensures that the Material Icons font is""")

lobster_ui = r'''  Future<void> _runLobsterExample(String filename) async {
    try {
      final code = await rootBundle.loadString('assets/lobster/$filename');
      var output = '';
      if (filename == 'Export JSON.lobster') {
        final base = sheet.name.replaceFirst(RegExp(r'\.cts$'), '');
        final entered = await _ask('Export JSON', 'Name of the exported file',
            text: '$base.json');
        if (entered == null || entered.trim().isEmpty) return;
        if (entered.contains('/') || entered.contains(String.fromCharCode(92))) {
          _redraw('Please enter a filename, not a path');
          return;
        }
        final name = entered.toLowerCase().endsWith('.json') ? entered : '$entered.json';
        output = (await _folder()) + '/' + name;
        if (await File(output).exists()) {
          if (!mounted) return;
          final overwrite = await showDialog<bool>(
            context: context,
            builder: (context) => AlertDialog(
              title: const Text('Replace file?'),
              content: Text(name),
              actions: [
                TextButton(onPressed: () => Navigator.pop(context, false),
                    child: const Text('Cancel')),
                TextButton(onPressed: () => Navigator.pop(context, true),
                    child: const Text('Replace')),
              ],
            ),
          );
          if (overwrite != true) return;
        }
      }
      final (error, status) = sheet.runLobster(
          filename, code, output, await _folder());
      _redraw(error.isNotEmpty ? error :
          status.isNotEmpty ? status : 'Lobster script finished');
    } catch (e) {
      if (mounted) _redraw('Could not run Lobster script: $e');
    }
  }

  Future<void> _runLobsterFile() async {
    try {
      final file = await openFile(
        acceptedTypeGroups: [const XTypeGroup(label: 'Lobster scripts', extensions: ['lobster'])],
        initialDirectory: await _folder(),
      );
      if (file == null) return;
      final (error, status) = sheet.runLobster(file.path, '', '', await _folder());
      _redraw(error.isNotEmpty ? error :
          status.isNotEmpty ? status : 'Lobster script finished');
    } catch (e) {
      if (mounted) _redraw('Could not run Lobster script: $e');
    }
  }

'''
replace("mobile/lib/main.dart",
"""  void _new() => _show(Sheet.create(3, 3));""",
lobster_ui + """  void _new() => _show(Sheet.create(3, 3));""")

replace("mobile/lib/main.dart",
"""              MenuItemButton(onPressed: _exportPdf, child: const Text('Export PDF…')),
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""",
"""              MenuItemButton(onPressed: _exportPdf, child: const Text('Export PDF…')),
              SubmenuButton(
                menuChildren: [
                  MenuItemButton(
                    onPressed: () => _runLobsterExample('Statistics.lobster'),
                    child: const Text('Statistics'),
                  ),
                  MenuItemButton(
                    onPressed: () => _runLobsterExample('Export JSON.lobster'),
                    child: const Text('Export JSON…'),
                  ),
                  MenuItemButton(onPressed: _runLobsterFile,
                    child: const Text('Run script file…')),
                ],
                child: const Text('Lobster'),
              ),
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""")

write("tests/lobster_core_smoke.cpp", r'''#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>

namespace treesheets { struct Core; }
extern "C" {
void ts_init(void (*font)(int, int, int *, int *), int (*textwidth)(const int *, int));
treesheets::Core *ts_new(int xs, int ys);
const char *ts_type(treesheets::Core *doc, const char *text);
const char *ts_run_lobster(treesheets::Core *doc, const char *filename, const char *code,
                           const char *savepath, const char *datadir);
const char *ts_lobster_status();
void ts_close(treesheets::Core *doc);
}

static int selected_font_size = 12;
static void MeasureFont(int size, int, int *height, int *ascent) {
    selected_font_size = std::max(size, 1);
    *height = selected_font_size;
    *ascent = std::max(1, selected_font_size * 3 / 4);
}
static int MeasureText(const int *, int length) {
    return length * std::max(1, selected_font_size * 2 / 3);
}
static bool Require(bool condition, const std::string &message) {
    if (!condition) std::cerr << message << '\n';
    return condition;
}

int main(int argc, char **argv) {
    if (argc != 5) {
        std::cerr << "usage: lobster_core_smoke STATISTICS EXPORT_JSON OUTPUT_JSON SCRIPT_DIR\n";
        return 2;
    }
    const std::string statistics = argv[1], export_json = argv[2];
    const std::string output = argv[3], script_dir = argv[4];
    std::filesystem::remove(output);

    ts_init(MeasureFont, MeasureText);
    auto *doc = ts_new(3, 3);
    if (!doc) return 3;
    bool ok = true;

    const char *typed = ts_type(doc, "alpha");
    ok &= Require(typed && !*typed, std::string("Could not populate the test document: ") +
                  (typed ? typed : "(null)"));

    const char *error = ts_run_lobster(doc, statistics.c_str(), "", "", script_dir.c_str());
    ok &= Require(error && !*error, std::string("Statistics.lobster failed: ") +
                  (error ? error : "(null)"));
    const std::string stats = ts_lobster_status();
    ok &= Require(stats.find("1 cell(s)") != std::string::npos &&
                  stats.find("5 character(s)") != std::string::npos,
                  "Unexpected Statistics.lobster result: " + stats);

    error = ts_run_lobster(doc, export_json.c_str(), "", output.c_str(), script_dir.c_str());
    ok &= Require(error && !*error, std::string("Export JSON.lobster failed: ") +
                  (error ? error : "(null)"));
    const std::string status = ts_lobster_status();
    ok &= Require(status.find("successful") != std::string::npos,
                  "Unexpected JSON export status: " + status);

    std::ifstream in(output, std::ios::binary);
    const std::string json((std::istreambuf_iterator<char>(in)),
                           std::istreambuf_iterator<char>());
    ok &= Require(!json.empty() && json.find("\"alpha\"") != std::string::npos,
                  "Export JSON.lobster did not write the expected document.");

    ts_close(doc);
    if (!ok) return 1;
    std::cout << "Both official Lobster examples passed in-process.\n";
    return 0;
}
''')

print("Lobster core patch applied.")
