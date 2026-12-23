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

write("cmake/LobsterCore.cmake", """# In-process Lobster scripting for TreeSheetsCore (Flutter/mobile frontend).
# Keep the Lobster revision and engine configuration in sync with cmake/Lobster.cmake.
FetchContent_Declare(
    lobster
    URL https://github.com/aardappel/lobster/archive/refs/tags/v2026.9.tar.gz
    URL_HASH SHA256=4f1de38fb65faf654092c407b2420411a6bfae0cdce186a97844e5f200a399ac
)
FetchContent_MakeAvailable(lobster)

# The upstream Android platform layer assumes SDL is present. TreeSheets' Flutter
# app owns storage paths and embeds the standard modules, so remove that SDL
# dependency and use the app data directory passed to InitLobster instead.
set(_lobster_platform_cpp "${lobster_SOURCE_DIR}/dev/src/platform.cpp")
file(READ "${_lobster_platform_cpp}" _lobster_platform_source)
string(REPLACE
    [=[    #include "lobster/sdlincludes.h"  // FIXME
]=]
    ""
    _lobster_platform_source
    "${_lobster_platform_source}")
set(_lobster_platform_before "${_lobster_platform_source}")
string(REPLACE
    [=[    #if defined(__ANDROID__)
        // FIXME: removed SDL dependency for other platforms. So on Android, move calls to
        // SDL_AndroidGetInternalStoragePath into SDL and pass the results into here somehow.
        SDL_Init(0); // FIXME: Is this needed? bad dependency.
        auto internalstoragepath = SDL_GetAndroidInternalStoragePath();
        auto externalstoragepath = SDL_GetAndroidExternalStoragePath();
        LOG_DEBUG(internalstoragepath);
        LOG_DEBUG(externalstoragepath);
        if (internalstoragepath) data_dirs.push_back(internalstoragepath + string_view("/"));
        // For some reason, the above SDL functionality doesn't actually work,
        // we have to use the relative path only to access APK files:
        data_dirs.clear();  // FIXME.
        data_dirs.push_back("");
        if (externalstoragepath) {
            auto write_dir = externalstoragepath + string_view("/");
            write_dirs.push_back(write_dir);
            data_dirs.push_back(write_dir);
        }
]=]
    [=[    #if defined(__ANDROID__)
        // Storage is owned by the Flutter host. maindir is its app-visible data directory.
        // Keep the empty search root for modules supplied by the embedded-file loader.
        data_dirs.push_back("");
        if (!maindir.empty()) {
            auto write_dir = SanitizePath(maindir);
            if (write_dir.back() != '/') write_dir += "/";
            write_dirs.push_back(write_dir);
            data_dirs.push_back(write_dir);
        }
]=]
    _lobster_platform_source
    "${_lobster_platform_source}")
if(_lobster_platform_source STREQUAL _lobster_platform_before)
    message(FATAL_ERROR "Could not apply the Android no-SDL platform patch to Lobster")
endif()
file(WRITE "${_lobster_platform_cpp}" "${_lobster_platform_source}")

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
# Runtime scripts are compiled to native code at execution time. Lobster disables
# its JIT by default on Android, which is only suitable for AOT-compiled programs.
# Explicitly enable its in-process TinyCC backend for the embedded scripting runtime.
target_compile_definitions(lobster PUBLIC "LOBSTER_ENGINE=0" "VM_JIT_MODE=1")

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
    "LoadDocument", "NewDocument", "SaveDocument", "SaveDocumentAs", "SetPassword",
    "SetAutoExport", "GetAutoExport", "SelectCurrent", "SelectRange", "SortSelection",
    "SetFormula", "SetText", "SetNote", "CreateGrid", "InsertColumn", "InsertRow",
    "SetRowText", "Delete", "SetBackgroundColor", "SetTextColor", "SetTextFiltered",
    "IsTextFiltered", "SetBorderColor", "GetRelativeSize", "SetRelativeSize", "SetStyle",
    "GetStyle", "SetSpanStyle", "GetSpanStyle", "SetSpanTextColor", "GetSpanTextColor",
    "SetLink", "GetLink", "SetTextAlignment", "GetTextAlignment", "SetVerticalAlignment",
    "GetVerticalAlignment", "GetRenderStyle", "IsVerticalLayout", "GetColWidth", "SetColWidth",
    "SetAgentResult", "CloseAgentSocket", "SetWindowSize", "GetLastEdit", "IsTag", "HasImage",
    "SetImageDisplayScale", "RemoveImage", "SetImage", "Undo", "Redo", "GetCellType",
    "IsFolded", "SetFolded", "GetBackgroundColor", "GetTextColor", "GetBorderColor",
    "FindExact", "CopyCurrent", "PasteIntoCurrent", "GetSubtreeText", "SetCellType",
    "Evaluate", "GridNumbers", "GetPath", "GoToPath", "FindText", "ExportImage", "ScreenRect",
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
    std::string agent_result;
    bool changed = false;
    Cell *lowestcommonancestor = nullptr;
    Cell *textundocell = nullptr;
    std::unique_ptr<Cell> script_clipboard;
    int script_clipboard_colwidth = 0;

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
    bool LoadDocument(const char *filename, const char *password) override {
        if (!doc || !filename || !*filename) return false;
        wxFFileInputStream stream(wxString::FromUTF8(filename));
        if (!stream.IsOk()) return false;
        Core::Loaded loaded;
        wxString pass = password ? wxString::FromUTF8(password) : wxString();
        const auto error = doc->Read(stream, password ? &pass : nullptr,
            [](bool, wxString &) { return false; }, loaded);
        if (!error.IsEmpty()) return false;
        doc->filename = wxString::FromUTF8(filename);
        doc->InitCellSelect(loaded.selected, loaded.xs, loaded.ys);
        if (loaded.zoomlevel != 0) doc->Zoom(loaded.zoomlevel, true);
        current = doc->root.get();
        FinishChange();
        return true;
    }
    void NewDocument(int cols, int rows) override {
        if (!doc || cols < 1 || rows < 1 ||
            static_cast<int64_t>(cols) * rows > script::max_new_grid_cells) return;
        doc->root = Core::NewRoot(cols, rows);
        doc->filename.clear();
        doc->InitCellSelect(nullptr, 1, 1);
        current = doc->root.get();
        lowestcommonancestor = textundocell = nullptr;
        changed = true;
        FinishChange();
    }
    bool SaveDocument(bool saveas) override {
        if (!doc) return false;
        auto filename = saveas || doc->filename.empty()
            ? save_path : doc->filename.utf8_string();
        if (filename.empty()) return false;
        const auto error = doc->Save(wxString::FromUTF8(filename.c_str()));
        if (error.IsEmpty()) {
            status = "Saved " + filename;
            return true;
        }
        status = error.utf8_string();
        return false;
    }
    bool SaveDocumentAs(const char *filename) override {
        if (!doc || !filename || !*filename) return false;
        std::string target(filename);
        if (target.find_last_of('.') == std::string::npos) target += ".cts";
        const auto error = doc->Save(wxString::FromUTF8(target.c_str()));
        if (error.IsEmpty()) {
            status = "Saved " + target;
            return true;
        }
        status = error.utf8_string();
        return false;
    }
    bool SetPassword(const char *) override {
        status = "Setting document passwords is not available in the mobile Core.";
        return false;
    }
    void SetAutoExport(int html, bool pdf) override {
        if (!doc) return;
        doc->autohtmlexport = html;
        doc->autopdfexport = pdf;
        doc->modified = true;
    }
    std::pair<int, bool> GetAutoExport() override {
        return doc ? std::pair<int, bool>(doc->autohtmlexport, doc->autopdfexport)
                   : std::pair<int, bool>(0, false);
    }
    void SelectCurrent() override {
        if (doc && current && current->parent)
            doc->SetSelect(current->parent->grid->FindCell(current));
    }
    void SelectRange(int x, int y, int xs, int ys) override {
        if (!doc || !current || !current->grid || x < 0 || y < 0 || xs < 1 || ys < 1 ||
            x + xs > current->grid->xs || y + ys > current->grid->ys) return;
        doc->SetSelect(Selection(current->grid, x, y, xs, ys));
    }
    bool SortSelection(bool descending) override {
        if (!doc || !doc->selected.grid ||
            (doc->selected.xs != 1 && doc->selected.ys <= 1)) return false;
        AddUndoIfNecessary(doc->selected.grid->cell);
        doc->selected.grid->Sort(doc->selected, descending);
        changed = true;
        return true;
    }
    void SetFormula(std::string_view value) override {
        if (!current || !current->parent) return;
        AddTextUndoIfNecessary();
        if (!value.empty())
            current->text.SetText(wxString::FromUTF8(value.data(), value.size()));
        current->celltype = value.empty() ? CT_DATA : CT_FORMULA;
        current->formula = nullptr;
        current->SyncFormula();
        doc->formulasdirty = true;
        changed = true;
    }
    void SetText(std::string_view value) override {
        if (!current || !current->parent) return;
        AddTextUndoIfNecessary();
        current->text.SetText(wxString::FromUTF8(value.data(), value.size()));
        if (current->celltype == CT_FORMULA) current->celltype = CT_DATA;
        current->SyncFormula();
        changed = true;
    }
    void SetNote(std::string_view value) override {
        if (!current || !current->parent) return;
        AddUndoIfNecessary();
        current->note = wxString::FromUTF8(value.data(), value.size());
        changed = true;
    }
    void CreateGrid(int cols, int rows) override {
        if (!current || cols < 1 || rows < 1 ||
            static_cast<int64_t>(cols) * rows > script::max_new_grid_cells) return;
        AddUndoIfNecessary();
        current->AddGrid(cols, rows);
        changed = true;
    }
    void InsertColumn(int x, bool likenext) override {
        if (!current || !current->grid || x < 0 || x > current->grid->xs) return;
        AddUndoIfNecessary();
        current->grid->InsertCells(x, -1, 1, 0, nullptr, likenext);
        changed = true;
    }
    void InsertRow(int y, bool likenext) override {
        if (!current || !current->grid || y < 0 || y > current->grid->ys) return;
        AddUndoIfNecessary();
        current->grid->InsertCells(-1, y, 0, 1, nullptr, likenext);
        changed = true;
    }
    void SetRowText(int y, const std::vector<std::string_view> &values) override {
        if (!current || !current->grid || y < 0 || y >= current->grid->ys ||
            values.size() > static_cast<size_t>(current->grid->xs)) return;
        AddUndoIfNecessary();
        for (size_t x = 0; x < values.size(); x++) {
            auto *cell = current->grid->C(static_cast<int>(x), y).get();
            cell->text.SetText(wxString::FromUTF8(values[x].data(), values[x].size()));
            if (cell->celltype == CT_FORMULA) cell->celltype = CT_DATA;
            cell->SyncFormula();
        }
        changed = true;
    }
    void Delete(int x, int y, int xs, int ys) override {
        if (!current || !current->grid || x < 0 || y < 0 || xs < 1 || ys < 1 ||
            x + xs > current->grid->xs || y + ys > current->grid->ys) return;
        AddUndoIfNecessary();
        Selection selection(current->grid, x, y, xs, ys);
        current->grid->MultiCellDeleteSub(doc, selection);
        doc->SetSelect(Selection());
        doc->Zoom(-1, true);
        changed = true;
    }
    void SetBackgroundColor(uint32_t color, bool recursive) override {
        if (!current) return;
        AddUndoIfNecessary();
        current->ForCells(recursive, [&](Cell *cell) { cell->cellcolor = color; });
        changed = true;
    }
    void SetTextColor(uint32_t color, bool recursive) override {
        if (!current) return;
        AddUndoIfNecessary();
        current->ForCells(recursive, [&](Cell *cell) { cell->textcolor = color; });
        changed = true;
    }
    void SetTextFiltered(bool filtered) override {
        if (!current || !current->parent) return;
        AddUndoIfNecessary();
        current->text.filtered = filtered;
        changed = true;
    }
    bool IsTextFiltered() override { return current && current->text.filtered; }
    void SetBorderColor(uint32_t color, bool recursive) override {
        if (!current || !current->grid) return;
        AddUndoIfNecessary();
        current->ForCells(recursive, [&](Cell *cell) {
            if (cell->grid) cell->grid->bordercolor = color;
        });
        changed = true;
    }
    int GetRelativeSize() override { return current ? -current->text.relsize : 0; }
    void SetRelativeSize(int size) override {
        if (!current) return;
        AddTextUndoIfNecessary();
        current->text.relsize = -std::clamp(size, -10, 10);
        changed = true;
    }
    void SetStyle(int style) override {
        if (!current) return;
        AddTextUndoIfNecessary();
        current->text.stylebits = style;
        current->text.runs.clear();
        changed = true;
    }
    int GetStyle() override { return current ? current->text.stylebits : 0; }
    int TextPos(int utf8pos) {
        if (!current) return 0;
        const auto text = current->text.t.utf8_string();
        return static_cast<int>(wxString::FromUTF8(
            text.data(), std::min<size_t>(std::max(utf8pos, 0), text.size())).Len());
    }
    void SetSpanStyle(int start, int size, int style) override {
        if (!current) return;
        AddTextUndoIfNecessary();
        auto &text = current->text;
        text.runs.Modify(TextPos(start), TextPos(start + size), static_cast<int>(text.t.Len()),
                         text.stylebits, [&](TextRun &run) { run.stylebits = style; });
        text.CheckRuns();
        changed = true;
    }
    int GetSpanStyle(int pos) override {
        if (!current) return 0;
        auto *run = current->text.runs.At(TextPos(pos));
        return run ? run->stylebits : current->text.stylebits;
    }
    void SetSpanTextColor(int start, int size, uint32_t color) override {
        if (!current) return;
        AddTextUndoIfNecessary();
        current->text.SetRunColor(color, TextPos(start), TextPos(start + size));
        changed = true;
    }
    uint32_t GetSpanTextColor(int pos) override {
        if (!current) return 0;
        auto *run = current->text.runs.At(TextPos(pos));
        return run && run->hascolor ? run->color : current->textcolor;
    }
    void SetLink(int start, int size, std::string_view target, bool internal) override {
        if (!current) return;
        AddTextUndoIfNecessary();
        auto &text = current->text;
        text.links.Set(TextPos(start), TextPos(start + size), static_cast<int>(text.t.Len()),
                       internal, wxString::FromUTF8(target.data(), target.size()));
        text.CheckRuns();
        changed = true;
    }
    std::pair<std::string, bool> GetLink(int pos) override {
        if (!current) return {};
        auto *link = current->text.links.At(TextPos(pos));
        return link ? std::pair(link->target.utf8_string(), link->internal)
                    : std::pair(std::string(), false);
    }
    void SetTextAlignment(int align) override {
        if (!current) return;
        AddUndoIfNecessary();
        current->textalign = align;
        changed = true;
    }
    int GetTextAlignment() override { return current ? current->textalign : 0; }
    void SetVerticalAlignment(int align) override {
        if (!current) return;
        AddUndoIfNecessary();
        current->vertalign = align;
        changed = true;
    }
    int GetVerticalAlignment() override { return current ? current->vertalign : 0; }
    int GetRenderStyle() override { return current ? current->drawstyle : 0; }
    bool IsVerticalLayout() override { return current && current->verticaltextandgrid; }
    int GetColWidth() override {
        return current && current->parent ? current->parent->grid->GetColWidth(current) : 0;
    }
    void SetColWidth(int width) override {
        if (!current || !current->parent) return;
        AddUndoIfNecessary(current->parent);
        current->parent->grid->SetColWidth(current, std::max(width, g_min_colwidth));
        changed = true;
    }
    void SetAgentResult(std::string_view result) override {
        agent_result.assign(result.data(), result.size());
    }
    void CloseAgentSocket() override {}
    void SetWindowSize(int, int) override {}
    int64_t GetLastEdit() override {
        return current ? current->text.lastedit.GetValue().GetValue() : 0;
    }
    bool IsTag() override { return current && current->IsTag(doc); }
    bool HasImage() override { return current && current->text.image != nullptr; }
    void SetImageDisplayScale(int scale) override {
        if (!current || scale <= 0 || scale == 100 || !current->text.image) return;
        auto *old = current->text.image;
        AddUndoIfNecessary();
        auto image = std::make_unique<Image>(old->hash, old->display_scale / (scale / 100.0),
                                             std::vector<uint8_t>(old->data), old->type);
        current->text.image = image.get();
        sys->imagelist.push_back(std::move(image));
        current->ResetLayout();
        changed = true;
    }
    void RemoveImage() override {
        if (!current) return;
        AddUndoIfNecessary();
        current->text.image = nullptr;
        changed = true;
    }
    bool SetImage(std::string_view filename) override {
        if (!current || !current->parent || filename.empty()) return false;
        size_t size = 0;
        const std::string path(filename);
        auto *buffer = reinterpret_cast<uint8_t *>(loadfile(path.c_str(), &size));
        if (!buffer) return false;
        std::vector<uint8_t> data(buffer, buffer + size);
        free(buffer);
        SelectCurrent();
        const auto error = doc->SetImage(std::move(data), 400);
        changed = true;
        return error.IsEmpty();
    }
    bool Undo() override {
        if (!doc || doc->undolist.empty()) return false;
        doc->Undo(doc->undolist, doc->redolist);
        current = doc->root.get();
        lowestcommonancestor = textundocell = nullptr;
        changed = true;
        return true;
    }
    bool Redo() override {
        if (!doc || doc->redolist.empty()) return false;
        doc->Undo(doc->redolist, doc->undolist, true);
        current = doc->root.get();
        lowestcommonancestor = textundocell = nullptr;
        changed = true;
        return true;
    }
    int GetCellType() override { return current ? current->celltype : CT_DATA; }
    bool IsFolded() override { return current && current->grid && current->grid->folded; }
    void SetFolded(bool folded) override {
        if (!current || !current->grid) return;
        AddUndoIfNecessary();
        current->grid->folded = folded;
        changed = true;
    }
    uint32_t GetBackgroundColor() override { return current ? current->cellcolor : 0; }
    uint32_t GetTextColor() override { return current ? current->textcolor : 0; }
    uint32_t GetBorderColor() override {
        return current && current->grid ? current->grid->bordercolor : 0;
    }
    bool FindExact(std::string_view text) override {
        if (!current) return false;
        auto *found = current->FindExact(wxString::FromUTF8(text.data(), text.size()));
        if (!found) return false;
        current = found;
        return true;
    }
    void CopyCurrent() override {
        if (!current) return;
        script_clipboard = current->Clone(nullptr);
        script_clipboard_colwidth = current->ColWidth();
    }
    bool PasteIntoCurrent() override {
        if (!doc || !script_clipboard || !current || !current->parent) return false;
        auto selection = current->parent->grid->FindCell(current);
        if (!selection.grid) return false;
        AddUndoIfNecessary();
        auto *parent = current->parent;
        const int x = selection.x, y = selection.y;
        current->Paste(doc, script_clipboard.get(), selection, PASTE_FIT, script_clipboard_colwidth);
        current = parent->grid->C(x, y).get();
        changed = true;
        return true;
    }
    std::string GetSubtreeText(int format) override { return CellText(current, format); }
    std::string CellText(Cell *cell, int format) {
        if (!cell) return {};
        if (format == 3) return CellJSON(cell);
        if (!cell->grid) return cell->text.t.utf8_string();
        const int export_format = format == 1 ? A_EXPCSV : (format == 2 ? A_EXPXML : A_EXPTEXT);
        return cell->grid->ToText(0, Selection(), export_format, doc, false, cell).utf8_string();
    }
    std::string CellJSON(Cell *cell) {
        std::string result = "\"";
        for (unsigned char ch : cell->text.t.utf8_string()) {
            if (ch < 0x20) result += wxString::Format("\\u%04x", ch).utf8_string();
            else {
                if (ch == '"' || ch == '\\') result += '\\';
                result += static_cast<char>(ch);
            }
        }
        result += "\"";
        if (!cell->grid) return result;
        result = "{\"text\": " + result + ", \"grid\": [";
        for (int y = 0; y < cell->grid->ys; y++) {
            result += y ? ", [" : "[";
            for (int x = 0; x < cell->grid->xs; x++)
                result += (x ? ", " : "") + CellJSON(cell->grid->C(x, y).get());
            result += "]";
        }
        return result + "]}";
    }
    void SetCellType(int type) override {
        if (!current || type < CT_DATA || type > CT_FORMULA) return;
        AddUndoIfNecessary();
        current->celltype = type == CT_CODE ? sys->evaluator.InferCellType(current->text) : type;
        current->SyncFormula();
        doc->formulasdirty = true;
        changed = true;
    }
    std::string Evaluate(int format) override {
        if (!doc || !current) return {};
        AddUndoIfNecessary();
        doc->RecalcFormulas();
        auto result = current->Eval(sys->evaluator);
        sys->evaluator.ClearVars();
        changed = true;
        return result ? CellText(result.get(), format) : std::string();
    }
    std::vector<double> GridNumbers() override {
        return current && current->grid ? current->grid->Numbers() : std::vector<double>();
    }
    static std::vector<int> PathOf(Cell *cell) {
        std::vector<int> path;
        for (; cell && cell->parent; cell = cell->parent) {
            auto selection = cell->parent->grid->FindCell(cell);
            path.insert(path.begin(), selection.x + selection.y * selection.grid->xs);
        }
        return path;
    }
    std::vector<int> GetPath() override { return PathOf(current); }
    int GoToPath(const std::vector<int> &path) override {
        if (!doc) return 0;
        auto *cell = doc->root.get();
        for (int i = 0; i < static_cast<int>(path.size()); i++) {
            if (!cell->grid || path[i] < 0 || path[i] >= cell->grid->xs * cell->grid->ys)
                return i;
            cell = cell->grid->cells[path[i]].get();
        }
        current = cell;
        return -1;
    }
    std::vector<std::vector<int>> FindText(std::string_view value, bool ignorecase) override {
        if (!current) return {};
        auto needle = wxString::FromUTF8(value.data(), value.size());
        if (ignorecase) needle.MakeLower();
        std::vector<std::vector<int>> paths;
        current->ForCells(true, [&](Cell *cell) {
            if ((ignorecase ? cell->text.t.Lower() : cell->text.t).Find(needle) >= 0)
                paths.push_back(PathOf(cell));
        });
        return paths;
    }
    bool ExportImage(std::string_view) override { return false; }
    script::ibox ScreenRect() override {
        if (!doc || !current) return {};
        return {script::icoord(current->GetX(doc), current->GetY(doc)),
                script::icoord(current->sx, current->sy)};
    }
    void Finish() { FinishChange(); }

private:
    std::string JoinPath(std::string_view relative) const {
        if (data_dir.empty()) return std::string(relative);
        if (relative.empty()) return data_dir;
        return data_dir + "/" + std::string(relative);
    }
    void AddUndoIfNecessary(Cell *cell = nullptr) {
        if (!doc) return;
        if (!cell) cell = current;
        changed = true;
        if (!cell) return;
        if (lowestcommonancestor == nullptr) {
            UpdateLowestCommonAncestor(cell, textundocell == nullptr);
        } else {
            for (auto *parent = cell; parent != nullptr; parent = parent->parent) {
                if (parent == lowestcommonancestor) return;
            }
            UpdateLowestCommonAncestor(cell, false);
        }
    }
    void UpdateLowestCommonAncestor(Cell *cell, bool newgeneration) {
        lowestcommonancestor = cell->parent ? cell->parent : cell;
        doc->AddUndo(lowestcommonancestor, newgeneration);
    }
    void AddTextUndoIfNecessary() {
        if (!doc || !current || !current->parent) return;
        if (textundocell == current) return;
        if (lowestcommonancestor || textundocell || doc->LastUndoSameCellTextEdit(current)) {
            AddUndoIfNecessary();
            return;
        }
        textundocell = current;
        doc->AddUndo(current, true, true);
        changed = true;
    }
    void FinishChange() {
        if (!doc) return;
        if (changed && doc->root) {
            doc->root->ResetChildren();
            doc->UpdateLayout();
        }
        changed = false;
        lowestcommonancestor = textundocell = nullptr;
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

static inline MobileScriptInterface *mobile_lobster = nullptr;
static inline bool mobile_lobster_initialized = false;
static inline std::string mobile_lobster_init_error;
    static inline std::string mobile_lobster_agent_result;

static std::string RunMobileLobster(Core *doc, const char *filename, const char *code,
                                    const char *savepath, const char *datadir) {
    if (doc == nullptr) return "No active TreeSheets document.";
    if (!mobile_lobster) mobile_lobster = new MobileScriptInterface();
    mobile_lobster->Attach(doc, savepath, datadir);
    if (!mobile_lobster_initialized) {
        mobile_lobster_init_error = script::InitLobster(
            mobile_lobster, mobile_lobster->data_dir.c_str(), "", false, MobileTreeSheetsLoader);
        if (!mobile_lobster_init_error.empty()) return mobile_lobster_init_error;
        mobile_lobster_initialized = true;
    }
    try {
        const std::string_view source = code && *code ? std::string_view(code) : std::string_view();
        auto error = script::RunLobster(filename ? filename : "script.lobster", source);
        mobile_lobster->Finish();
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
    return treesheets::mobile_lobster ? treesheets::mobile_lobster->status.c_str() : "";
}
#endif

""")

replace("mobile/android/app/build.gradle.kts",
"""arguments += listOf("-DTREESHEETS_CORE_ONLY=ON", "-DENABLE_IPO=OFF")""",
"""arguments += listOf("-DTREESHEETS_CORE_ONLY=ON", "-DENABLE_IPO=OFF", "-DENABLE_LOBSTER=ON")""")

replace("mobile/lib/core.dart",
"""import 'package:material_ui/material_ui.dart';""",
"""import 'package:material_ui/material_ui.dart';""")

replace("mobile/lib/core.dart",
"""var _started = false;""",
"""late final _runLobster = _lib.lookupFunction<
  Pointer<Utf8> Function(Pointer, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>),
  Pointer<Utf8> Function(Pointer, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>, Pointer<Utf8>)
>('ts_run_lobster');
late final _lobsterStatus = _lib.lookupFunction<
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

  Future<String?> _lobsterSavePath(String scriptPath, String source) async {
    // The mobile native interface has no synchronous save dialog. Supply a path
    // from Flutter whenever a script asks TreeSheets for a save filename.
    if (!RegExp(r'\bts\.get_filename_from_user\s*\(\s*true\s*\)')
        .hasMatch(source)) {
      return '';
    }

    final scriptName = scriptPath.split('/').last;
    final base = scriptName.replaceFirst(
        RegExp(r'\.lobster
    final file = File(path);
    if (!await file.exists()) {
      if (mounted) _redraw('Script file does not exist: $path');
      return;
    }
    final controller = TextEditingController(text: await file.readAsString());
    final editorScroll = ScrollController();
    final gutterScroll = ScrollController();
    var syncingScroll = false;
    void syncScroll(ScrollController source, ScrollController target) {
      if (syncingScroll || !source.hasClients || !target.hasClients) return;
      syncingScroll = true;
      final offset = source.offset.clamp(0.0, target.position.maxScrollExtent);
      target.jumpTo(offset);
      syncingScroll = false;
    }
    void editorMoved() => syncScroll(editorScroll, gutterScroll);
    void gutterMoved() => syncScroll(gutterScroll, editorScroll);
    editorScroll.addListener(editorMoved);
    gutterScroll.addListener(gutterMoved);
    var output = '';
    var running = false;
    try {
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (dialogContext) => StatefulBuilder(
          builder: (dialogContext, setEditorState) {
            final lineCount = '\n'.allMatches(controller.text).length + 1;
            final screen = MediaQuery.sizeOf(dialogContext);
            return Dialog(
              insetPadding: const EdgeInsets.all(12),
              child: SizedBox(
                width: min(760.0, screen.width - 24),
                height: min(680.0, screen.height - 24),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.code, size: 20),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              path.split(Platform.pathSeparator).last,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: Theme.of(dialogContext).textTheme.titleMedium,
                            ),
                          ),
                          IconButton(
                            tooltip: 'Close editor',
                            onPressed: () => Navigator.pop(dialogContext),
                            icon: const Icon(Icons.close),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Expanded(
                        child: DecoratedBox(
                          decoration: BoxDecoration(
                            color: Theme.of(dialogContext).colorScheme.surfaceContainerHighest
                                .withValues(alpha: 0.35),
                            border: Border.all(
                              color: Theme.of(dialogContext).colorScheme.outlineVariant,
                            ),
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              SizedBox(
                                width: 48,
                                child: ListView.builder(
                                  controller: gutterScroll,
                                  padding: const EdgeInsets.only(top: 8, bottom: 8),
                                  itemExtent: 18.85,
                                  itemCount: lineCount,
                                  itemBuilder: (context, index) => SizedBox(
                                    height: 18.85,
                                    child: Text(
                                      '${index + 1}',
                                      textAlign: TextAlign.right,
                                      style: const TextStyle(
                                        fontFamily: 'TreeSheetsMono',
                                        fontSize: 12,
                                        height: 1.45,
                                        color: Color(0xFF89929C),
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                              VerticalDivider(
                                width: 1,
                                thickness: 1,
                                color: Theme.of(dialogContext).colorScheme.outlineVariant,
                              ),
                              Expanded(
                                child: TextField(
                                  controller: controller,
                                  scrollController: editorScroll,
                                  expands: true,
                                  minLines: null,
                                  maxLines: null,
                                  keyboardType: TextInputType.multiline,
                                  textAlignVertical: TextAlignVertical.top,
                                  autocorrect: false,
                                  enableSuggestions: false,
                                  smartDashesType: SmartDashesType.disabled,
                                  smartQuotesType: SmartQuotesType.disabled,
                                  style: const TextStyle(
                                    fontFamily: 'TreeSheetsMono',
                                    fontSize: 13,
                                    height: 1.45,
                                  ),
                                  decoration: const InputDecoration(
                                    border: InputBorder.none,
                                    contentPadding: EdgeInsets.fromLTRB(12, 8, 12, 8),
                                  ),
                                  onChanged: (_) => setEditorState(() {}),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      if (output.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        Container(
                          constraints: const BoxConstraints(maxHeight: 112),
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: Theme.of(dialogContext).colorScheme.surfaceContainerHighest,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: Theme.of(dialogContext).colorScheme.outlineVariant,
                            ),
                          ),
                          child: SingleChildScrollView(
                            child: SelectableText(
                              output,
                              style: TextStyle(
                                fontFamily: 'TreeSheetsMono',
                                fontSize: 12,
                                color: output.startsWith('Error') ||
                                        output.startsWith('Run failed') ||
                                        output.startsWith('Save failed')
                                    ? Theme.of(dialogContext).colorScheme.error
                                    : Theme.of(dialogContext).colorScheme.onSurface,
                              ),
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              '${lineCount} lines',
                              style: Theme.of(dialogContext).textTheme.bodySmall,
                            ),
                          ),
                          TextButton(
                            onPressed: running ? null : () => Navigator.pop(dialogContext),
                            child: const Text('Close'),
                          ),
                          const SizedBox(width: 8),
                          OutlinedButton.icon(
                            onPressed: running ? null : () async {
                              try {
                                await file.writeAsString(controller.text, flush: true);
                                setEditorState(() => output = 'Saved ${file.path}');
                              } catch (e) {
                                setEditorState(() => output = 'Save failed: $e');
                              }
                            },
                            icon: const Icon(Icons.save_outlined),
                            label: const Text('Save'),
                          ),
                          const SizedBox(width: 8),
                          FilledButton.icon(
                            onPressed: running ? null : () async {
                              setEditorState(() {
                                running = true;
                                output = 'Running…';
                              });
                              try {
                                final (error, status) = sheet.runLobster(
                                  file.path, controller.text, '', await _folder(),
                                );
                                if (mounted) {
                                  _redraw(error.isNotEmpty ? error :
                                      status.isNotEmpty ? status : 'Lobster script finished');
                                }
                                setEditorState(() {
                                  output = error.isNotEmpty
                                      ? 'Run failed:\n$error'
                                      : status.isNotEmpty ? status : 'Script finished successfully.';
                                });
                              } catch (e) {
                                setEditorState(() => output = 'Run failed: $e');
                              } finally {
                                setEditorState(() => running = false);
                              }
                            },
                            icon: const Icon(Icons.play_arrow),
                            label: const Text('Run'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            );
          },
        ),
      );
    } finally {
      editorScroll.removeListener(editorMoved);
      gutterScroll.removeListener(gutterMoved);
      editorScroll.dispose();
      gutterScroll.dispose();
      controller.dispose();
    }
  }

  Future<void> _importLobsterScript(String rawName, List<int> bytes) async {
    final name = rawName
        .replaceAll(String.fromCharCode(92), '/')
        .split('/')
        .last
        .trim();
    if (name.isEmpty || !name.toLowerCase().endsWith('.lobster')) {
      _redraw('The selected document is not a .lobster script: $name');
      return;
    }

    final path = (await _folder()) + '/' + name;
    final destination = File(path);
    if (await destination.exists()) {
      final replace = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Replace local script?'),
          content: Text(
            'A script named "' + name +
            '" already exists in the TreeSheets script folder. Replace it with the selected file?',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Replace'),
            ),
          ],
        ),
      );
      if (replace != true) return;
    }
    await destination.writeAsBytes(bytes, flush: true);
    await _openLobsterEditor(path);
  }

  Future<void> _editLobsterFile() async {
    try {
      if (Platform.isAndroid) {
        final selected = await const MethodChannel('treesheets/storage')
            .invokeMapMethod<String, dynamic>('pickLobsterScript');
        if (selected == null) return;
        final name = selected['name'] as String? ?? '';
        final bytes = selected['bytes'];
        if (bytes is! List<int>) {
          throw StateError('Android did not return the selected script contents.');
        }
        await _importLobsterScript(name, bytes);
        return;
      }

      final picked = await openFile(
        acceptedTypeGroups: [const XTypeGroup(label: 'Lobster scripts', extensions: ['lobster'])],
        initialDirectory: await _folder(),
      );
      if (picked == null) return;
      await _importLobsterScript(picked.name, await picked.readAsBytes());
    } catch (e) {
      if (mounted) _redraw('Could not import Lobster script: $e');
    }
  }

  Future<void> _newLobsterFile() async {
    final entered = await _ask('New Lobster script', 'Filename', text: 'script.lobster');
    if (entered == null || entered.trim().isEmpty) return;
    if (entered.contains('/') || entered.contains(String.fromCharCode(92))) {
      _redraw('Please enter a filename, not a path');
      return;
    }
    final name = entered.toLowerCase().endsWith('.lobster') ? entered : '$entered.lobster';
    final path = (await _folder()) + '/' + name;
    final file = File(path);
    if (await file.exists()) {
      _redraw('A script with that name already exists');
      return;
    }
    try {
      await file.writeAsString('// Lobster script\n\n', flush: true);
      await _openLobsterEditor(path);
    } catch (e) {
      if (mounted) _redraw('Could not create Lobster script: $e');
    }
  }

  Future<void> _testLobsterExamples() async {
    final testSheet = Sheet.create(3, 3);
    final testPath = (await _folder()) + '/.treesheets-lobster-selftest.json';
    try {
      final typed = testSheet.type('alpha');
      if (typed.isNotEmpty) throw StateError('Could not create test document: $typed');

      final statistics = await rootBundle.loadString('assets/lobster/Statistics.lobster');
      final (statisticsError, statisticsStatus) = testSheet.runLobster(
          'Statistics.lobster', statistics, '', await _folder());
      if (statisticsError.isNotEmpty) throw StateError('Statistics.lobster: $statisticsError');
      if (!statisticsStatus.contains('1 cell(s)') ||
          !statisticsStatus.contains('5 character(s)')) {
        throw StateError('Unexpected Statistics.lobster result: $statisticsStatus');
      }

      final export = await rootBundle.loadString('assets/lobster/Export JSON.lobster');
      final (exportError, exportStatus) = testSheet.runLobster(
          'Export JSON.lobster', export, testPath, await _folder());
      if (exportError.isNotEmpty) throw StateError('Export JSON.lobster: $exportError');
      if (!exportStatus.contains('successful')) {
        throw StateError('Unexpected Export JSON.lobster result: $exportStatus');
      }
      final exported = File(testPath);
      if (!await exported.exists()) throw StateError('JSON export file was not created');
      final json = await exported.readAsString();
      if (!json.contains('"alpha"')) throw StateError('Exported JSON does not contain alpha');
      if (mounted) _redraw('Both official Lobster examples passed on Android');
    } catch (e) {
      if (mounted) _redraw('Lobster self-test failed: $e');
    } finally {
      try {
        await File(testPath).delete();
      } on FileSystemException catch (_) {}
      testSheet.close();
    }
  }

  Future<void> _runLobsterFile() async {
    try {
      final file = await openFile(
        acceptedTypeGroups: [const XTypeGroup(label: 'Lobster scripts', extensions: ['lobster'])],
        initialDirectory: await _folder(),
      );
      if (file == null) return;
      final source = await file.readAsString();
      final savePath = await _lobsterSavePath(file.path, source);
      if (savePath == null) return;
      final (error, status) = sheet.runLobster(
          file.path, source, savePath, await _folder());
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
                    MenuItemButton(onPressed: _newLobsterFile,
                      child: const Text('New script…')),
                    MenuItemButton(onPressed: _editLobsterFile,
                      child: const Text('Edit script…')),
                    MenuItemButton(onPressed: _runLobsterFile,
                      child: const Text('Run script file…')),
                    MenuItemButton(onPressed: _testLobsterExamples,
                      child: const Text('Test official examples')),
                  ],
                  child: const Text('Lobster'),
                ),
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""")

print("Lobster core patch applied.")
, caseSensitive: false), '');
    final isJson = base.toLowerCase().contains('json');
    final defaultName = isJson ? base + '.json' : base;
    final entered = await _ask(
        isJson ? 'Export JSON' : 'Save script output',
        'Name of the output file',
        text: defaultName);
    if (entered == null || entered.trim().isEmpty) return null;

    var name = entered.trim();
    if (name.contains('/') || name.contains(String.fromCharCode(92))) {
      _redraw('Please enter a filename, not a path');
      return null;
    }
    if (isJson && !name.toLowerCase().endsWith('.json')) {
      name += '.json';
    }

    final path = (await _folder()) + '/' + name;
    if (await File(path).exists()) {
      if (!mounted) return null;
      final overwrite = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Replace file?'),
          content: Text(name),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Replace'),
            ),
          ],
        ),
      );
      if (overwrite != true) return null;
    }
    return path;
  }

  Future<void> _openLobsterEditor(String path) async {
    final file = File(path);
    if (!await file.exists()) {
      if (mounted) _redraw('Script file does not exist: $path');
      return;
    }
    final controller = TextEditingController(text: await file.readAsString());
    final editorScroll = ScrollController();
    final gutterScroll = ScrollController();
    var syncingScroll = false;
    void syncScroll(ScrollController source, ScrollController target) {
      if (syncingScroll || !source.hasClients || !target.hasClients) return;
      syncingScroll = true;
      final offset = source.offset.clamp(0.0, target.position.maxScrollExtent);
      target.jumpTo(offset);
      syncingScroll = false;
    }
    void editorMoved() => syncScroll(editorScroll, gutterScroll);
    void gutterMoved() => syncScroll(gutterScroll, editorScroll);
    editorScroll.addListener(editorMoved);
    gutterScroll.addListener(gutterMoved);
    var output = '';
    var running = false;
    try {
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (dialogContext) => StatefulBuilder(
          builder: (dialogContext, setEditorState) {
            final lineCount = '\n'.allMatches(controller.text).length + 1;
            final screen = MediaQuery.sizeOf(dialogContext);
            return Dialog(
              insetPadding: const EdgeInsets.all(12),
              child: SizedBox(
                width: min(760.0, screen.width - 24),
                height: min(680.0, screen.height - 24),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.code, size: 20),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              path.split(Platform.pathSeparator).last,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: Theme.of(dialogContext).textTheme.titleMedium,
                            ),
                          ),
                          IconButton(
                            tooltip: 'Close editor',
                            onPressed: () => Navigator.pop(dialogContext),
                            icon: const Icon(Icons.close),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Expanded(
                        child: DecoratedBox(
                          decoration: BoxDecoration(
                            color: Theme.of(dialogContext).colorScheme.surfaceContainerHighest
                                .withValues(alpha: 0.35),
                            border: Border.all(
                              color: Theme.of(dialogContext).colorScheme.outlineVariant,
                            ),
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              SizedBox(
                                width: 48,
                                child: ListView.builder(
                                  controller: gutterScroll,
                                  padding: const EdgeInsets.only(top: 8, bottom: 8),
                                  itemExtent: 18.85,
                                  itemCount: lineCount,
                                  itemBuilder: (context, index) => SizedBox(
                                    height: 18.85,
                                    child: Text(
                                      '${index + 1}',
                                      textAlign: TextAlign.right,
                                      style: const TextStyle(
                                        fontFamily: 'TreeSheetsMono',
                                        fontSize: 12,
                                        height: 1.45,
                                        color: Color(0xFF89929C),
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                              VerticalDivider(
                                width: 1,
                                thickness: 1,
                                color: Theme.of(dialogContext).colorScheme.outlineVariant,
                              ),
                              Expanded(
                                child: TextField(
                                  controller: controller,
                                  scrollController: editorScroll,
                                  expands: true,
                                  minLines: null,
                                  maxLines: null,
                                  keyboardType: TextInputType.multiline,
                                  textAlignVertical: TextAlignVertical.top,
                                  autocorrect: false,
                                  enableSuggestions: false,
                                  smartDashesType: SmartDashesType.disabled,
                                  smartQuotesType: SmartQuotesType.disabled,
                                  style: const TextStyle(
                                    fontFamily: 'TreeSheetsMono',
                                    fontSize: 13,
                                    height: 1.45,
                                  ),
                                  decoration: const InputDecoration(
                                    border: InputBorder.none,
                                    contentPadding: EdgeInsets.fromLTRB(12, 8, 12, 8),
                                  ),
                                  onChanged: (_) => setEditorState(() {}),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      if (output.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        Container(
                          constraints: const BoxConstraints(maxHeight: 112),
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: Theme.of(dialogContext).colorScheme.surfaceContainerHighest,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: Theme.of(dialogContext).colorScheme.outlineVariant,
                            ),
                          ),
                          child: SingleChildScrollView(
                            child: SelectableText(
                              output,
                              style: TextStyle(
                                fontFamily: 'TreeSheetsMono',
                                fontSize: 12,
                                color: output.startsWith('Error') ||
                                        output.startsWith('Run failed') ||
                                        output.startsWith('Save failed')
                                    ? Theme.of(dialogContext).colorScheme.error
                                    : Theme.of(dialogContext).colorScheme.onSurface,
                              ),
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              '${lineCount} lines',
                              style: Theme.of(dialogContext).textTheme.bodySmall,
                            ),
                          ),
                          TextButton(
                            onPressed: running ? null : () => Navigator.pop(dialogContext),
                            child: const Text('Close'),
                          ),
                          const SizedBox(width: 8),
                          OutlinedButton.icon(
                            onPressed: running ? null : () async {
                              try {
                                await file.writeAsString(controller.text, flush: true);
                                setEditorState(() => output = 'Saved ${file.path}');
                              } catch (e) {
                                setEditorState(() => output = 'Save failed: $e');
                              }
                            },
                            icon: const Icon(Icons.save_outlined),
                            label: const Text('Save'),
                          ),
                          const SizedBox(width: 8),
                          FilledButton.icon(
                            onPressed: running ? null : () async {
                              setEditorState(() {
                                running = true;
                                output = 'Running…';
                              });
                              try {
                                final savePath = await _lobsterSavePath(
                                  file.path, controller.text,
                                );
                                if (savePath == null) {
                                  setEditorState(() => output = 'Run cancelled.');
                                  return;
                                }
                                final (error, status) = sheet.runLobster(
                                  file.path, controller.text, savePath, await _folder(),
                                );
                                if (mounted) {
                                  _redraw(error.isNotEmpty ? error :
                                      status.isNotEmpty ? status : 'Lobster script finished');
                                }
                                setEditorState(() {
                                  output = error.isNotEmpty
                                      ? 'Run failed:\n$error'
                                      : status.isNotEmpty ? status : 'Script finished successfully.';
                                });
                              } catch (e) {
                                setEditorState(() => output = 'Run failed: $e');
                              } finally {
                                setEditorState(() => running = false);
                              }
                            },
                            icon: const Icon(Icons.play_arrow),
                            label: const Text('Run'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            );
          },
        ),
      );
    } finally {
      editorScroll.removeListener(editorMoved);
      gutterScroll.removeListener(gutterMoved);
      editorScroll.dispose();
      gutterScroll.dispose();
      controller.dispose();
    }
  }

  Future<void> _importLobsterScript(String rawName, List<int> bytes) async {
    final name = rawName
        .replaceAll(String.fromCharCode(92), '/')
        .split('/')
        .last
        .trim();
    if (name.isEmpty || !name.toLowerCase().endsWith('.lobster')) {
      _redraw('The selected document is not a .lobster script: $name');
      return;
    }

    final path = (await _folder()) + '/' + name;
    final destination = File(path);
    if (await destination.exists()) {
      final replace = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Replace local script?'),
          content: Text(
            'A script named "' + name +
            '" already exists in the TreeSheets script folder. Replace it with the selected file?',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Replace'),
            ),
          ],
        ),
      );
      if (replace != true) return;
    }
    await destination.writeAsBytes(bytes, flush: true);
    await _openLobsterEditor(path);
  }

  Future<void> _editLobsterFile() async {
    try {
      if (Platform.isAndroid) {
        final selected = await const MethodChannel('treesheets/storage')
            .invokeMapMethod<String, dynamic>('pickLobsterScript');
        if (selected == null) return;
        final name = selected['name'] as String? ?? '';
        final bytes = selected['bytes'];
        if (bytes is! List<int>) {
          throw StateError('Android did not return the selected script contents.');
        }
        await _importLobsterScript(name, bytes);
        return;
      }

      final picked = await openFile(
        acceptedTypeGroups: [const XTypeGroup(label: 'Lobster scripts', extensions: ['lobster'])],
        initialDirectory: await _folder(),
      );
      if (picked == null) return;
      await _importLobsterScript(picked.name, await picked.readAsBytes());
    } catch (e) {
      if (mounted) _redraw('Could not import Lobster script: $e');
    }
  }

  Future<void> _newLobsterFile() async {
    final entered = await _ask('New Lobster script', 'Filename', text: 'script.lobster');
    if (entered == null || entered.trim().isEmpty) return;
    if (entered.contains('/') || entered.contains(String.fromCharCode(92))) {
      _redraw('Please enter a filename, not a path');
      return;
    }
    final name = entered.toLowerCase().endsWith('.lobster') ? entered : '$entered.lobster';
    final path = (await _folder()) + '/' + name;
    final file = File(path);
    if (await file.exists()) {
      _redraw('A script with that name already exists');
      return;
    }
    try {
      await file.writeAsString('// Lobster script\n\n', flush: true);
      await _openLobsterEditor(path);
    } catch (e) {
      if (mounted) _redraw('Could not create Lobster script: $e');
    }
  }

  Future<void> _testLobsterExamples() async {
    final testSheet = Sheet.create(3, 3);
    final testPath = (await _folder()) + '/.treesheets-lobster-selftest.json';
    try {
      final typed = testSheet.type('alpha');
      if (typed.isNotEmpty) throw StateError('Could not create test document: $typed');

      final statistics = await rootBundle.loadString('assets/lobster/Statistics.lobster');
      final (statisticsError, statisticsStatus) = testSheet.runLobster(
          'Statistics.lobster', statistics, '', await _folder());
      if (statisticsError.isNotEmpty) throw StateError('Statistics.lobster: $statisticsError');
      if (!statisticsStatus.contains('1 cell(s)') ||
          !statisticsStatus.contains('5 character(s)')) {
        throw StateError('Unexpected Statistics.lobster result: $statisticsStatus');
      }

      final export = await rootBundle.loadString('assets/lobster/Export JSON.lobster');
      final (exportError, exportStatus) = testSheet.runLobster(
          'Export JSON.lobster', export, testPath, await _folder());
      if (exportError.isNotEmpty) throw StateError('Export JSON.lobster: $exportError');
      if (!exportStatus.contains('successful')) {
        throw StateError('Unexpected Export JSON.lobster result: $exportStatus');
      }
      final exported = File(testPath);
      if (!await exported.exists()) throw StateError('JSON export file was not created');
      final json = await exported.readAsString();
      if (!json.contains('"alpha"')) throw StateError('Exported JSON does not contain alpha');
      if (mounted) _redraw('Both official Lobster examples passed on Android');
    } catch (e) {
      if (mounted) _redraw('Lobster self-test failed: $e');
    } finally {
      try {
        await File(testPath).delete();
      } on FileSystemException catch (_) {}
      testSheet.close();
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
                    MenuItemButton(onPressed: _newLobsterFile,
                      child: const Text('New script…')),
                    MenuItemButton(onPressed: _editLobsterFile,
                      child: const Text('Edit script…')),
                    MenuItemButton(onPressed: _runLobsterFile,
                      child: const Text('Run script file…')),
                    MenuItemButton(onPressed: _testLobsterExamples,
                      child: const Text('Test official examples')),
                  ],
                  child: const Text('Lobster'),
                ),
              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),""")

print("Lobster core patch applied.")
