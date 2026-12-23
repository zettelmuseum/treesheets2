# Restore the original TreeSheets XML import path in the headless Android core.
# wxWidgets already provides the parser; explicitly enable and link its XML component.
cmake = p.parent / "CMakeLists.txt"
cs = cmake.read_text()
old = '    set(wxUSE_GUI OFF CACHE BOOL "" FORCE)'
if cs.count(old) != 1:
    raise RuntimeError("Could not locate core-only wxWidgets options")
cs = cs.replace(old, old + '\n    set(wxUSE_XML ON CACHE BOOL "" FORCE)')
old = "target_link_libraries(TreeSheetsCore PRIVATE wx::base monocypher unibreak)"
if cs.count(old) != 1:
    raise RuntimeError("Could not locate TreeSheetsCore link libraries")
cs = cs.replace(old, "target_link_libraries(TreeSheetsCore PRIVATE wx::base wx::xml monocypher unibreak)")
cmake.write_text(cs)

cap = p.parent / "src/capi.h"
s = cap.read_text()
marker = "// The C functions a frontend other than wxWidgets' (see mobile/) uses a document through (see"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate capi.h header marker")
s = s.replace(marker, "#include <wx/xml/xml.h>\n\n" + marker)
s += "\nnamespace treesheets {\n"
s += r'''

// The original TreeSheets XML importer, adapted from System::Import for the headless core.
static bool TSXML_IsRunNode(wxXmlNode *node, wxXmlNode *child) {
    return node->GetName() == "cell" && child->GetType() == wxXML_ELEMENT_NODE &&
           child->GetName() == "run";
}

static int TSXML_GetNodes(wxXmlNode *node, std::vector<wxXmlNode *> &nodes,
                          std::vector<wxXmlAttribute *> *attributes = nullptr,
                          bool attributes_too = false) {
    for (auto *child = node->GetChildren(); child != nullptr; child = child->GetNext()) {
        if (child->GetType() == wxXML_ELEMENT_NODE && !TSXML_IsRunNode(node, child)) {
            nodes.push_back(child);
        }
    }
    if (attributes_too && attributes != nullptr) {
        for (auto *attribute = node->GetAttributes(); attribute != nullptr;
             attribute = attribute->GetNext()) {
            attributes->push_back(attribute);
        }
    }
    return static_cast<int>(nodes.size() + (attributes != nullptr ? attributes->size() : 0));
}

static uint TSXML_ParseColor(wxXmlNode *node, const wxString &name, uint def) {
    unsigned long color = 0;
    return node->GetAttribute(name, wxEmptyString).ToULong(&color, 0)
               ? static_cast<uint>(color) : def;
}

static void TSXML_FillRichText(Text &text, wxXmlNode *node) {
    std::vector<wxXmlNode *> parts;
    for (auto *child = node->GetChildren(); child != nullptr; child = child->GetNext()) {
        const auto type = child->GetType();
        if (type == wxXML_TEXT_NODE || type == wxXML_CDATA_SECTION_NODE ||
            TSXML_IsRunNode(node, child)) {
            parts.push_back(child);
        } else if (type == wxXML_ELEMENT_NODE) {
            break;
        }
    }
    for (size_t i = 0; i < parts.size(); i++) {
        auto *part = parts[i];
        if (part->GetType() == wxXML_ELEMENT_NODE) {
            auto content = part->GetNodeContent();
            if (content.IsEmpty()) continue;
            TextRun run;
            run.start = static_cast<int>(text.t.Len());
            run.len = static_cast<int>(content.Len());
            run.stylebits = wxAtoi(part->GetAttribute("stylebits", "0"));
            run.hascolor = part->HasAttribute("colorfg");
            run.color = TSXML_ParseColor(part, "colorfg", 0) & 0xFFFFFF;
            text.t.Append(content);
            text.runs.v.push_back(run);
        } else {
            auto content = part->GetContent();
            if (i + 1 == parts.size()) content.Trim();
            text.t.Append(content);
        }
    }
}

static void TSXML_SetGridSettings(Cell *cell, wxXmlNode *node) {
    cell->grid->folded = wxAtoi(node->GetAttribute("folded", "0")) != 0;
    cell->grid->bordercolor = TSXML_ParseColor(node, "bordercolor", g_bordercolor_default);
    cell->grid->user_grid_outer_spacing = std::clamp(
        wxAtoi(node->GetAttribute("outerspacing",
                                  wxString() << g_usergridouterspacing_default)),
        0, g_max_grid_outer_spacing);
}

static void TSXML_Fill(Cell *cell, wxXmlNode *node, bool attributes_too, int depth) {
    bool hasruns = false;
    if (node->GetName() == "cell") {
        for (auto *child = node->GetChildren(); child != nullptr; child = child->GetNext()) {
            if (TSXML_IsRunNode(node, child)) hasruns = true;
        }
    }
    if (hasruns) {
        TSXML_FillRichText(cell->text, node);
    } else {
        const auto &words = wxStringTokenize(
            node->GetType() == wxXML_ELEMENT_NODE ? node->GetNodeContent() : node->GetContent());
        for (size_t i = 0; i < words.GetCount(); i++) {
            if (!cell->text.t.IsEmpty()) cell->text.t.Append(L' ');
            cell->text.t.Append(words[i]);
        }
    }
    Text::FilterControls(cell->text.t);
    if (node->GetName() == "cell") {
        cell->text.relsize = -wxAtoi(node->GetAttribute("relsize", "0"));
        cell->text.stylebits = wxAtoi(node->GetAttribute("stylebits", "0"));
        cell->cellcolor = TSXML_ParseColor(node, "colorbg", g_cellcolor_default);
        cell->textcolor = TSXML_ParseColor(node, "colorfg", g_textcolor_default);
        cell->celltype = wxAtoi(node->GetAttribute("type", "0"));
        cell->note = node->GetAttribute("note");
        cell->SyncFormula();
        const auto align = wxAtoi(node->GetAttribute("align", "0"));
        cell->textalign = align >= TEXTALIGN_AUTO && align <= TEXTALIGN_RIGHT
                              ? align : TEXTALIGN_AUTO;
        const auto valign = wxAtoi(node->GetAttribute("valign", "0"));
        cell->vertalign = valign >= VERTALIGN_AUTO && valign <= VERTALIGN_BOTTOM
                              ? valign : VERTALIGN_AUTO;
    }
    cell->text.runs.Normalize(cell->text.stylebits);
    std::vector<wxXmlNode *> nodes;
    std::vector<wxXmlAttribute *> attributes;
    const auto numrows = TSXML_GetNodes(node, nodes, &attributes, attributes_too);
    if (numrows == 0 || depth >= g_max_depth) return;
    if (nodes.size() == 1 && (cell->text.t.IsEmpty() || nodes[0]->IsWhitespaceOnly()) &&
        nodes[0]->GetName() != "row") {
        TSXML_Fill(cell, nodes[0], attributes_too, depth + 1);
    } else {
        bool allrow = node->GetName() == "grid";
        for (auto *child : nodes) {
            if (child->GetName() != "row") { allrow = false; break; }
        }
        if (allrow) {
            int desiredxs = 0;
            for (size_t i = 0; i < nodes.size(); i++) {
                std::vector<wxXmlNode *> inner;
                const auto xs = TSXML_GetNodes(nodes[i], inner);
                if (i == 0) {
                    desiredxs = xs != 0 ? xs : 1;
                    cell->AddGrid(desiredxs, static_cast<int>(nodes.size()));
                    TSXML_SetGridSettings(cell, node);
                }
                for (int j = 0; j < desiredxs; j++) {
                    if (static_cast<size_t>(j) < inner.size()) {
                        TSXML_Fill(cell->grid->C(j, static_cast<int>(i)).get(), inner[j],
                                   attributes_too, depth + 1);
                    }
                }
            }
        } else {
            cell->AddGrid(1, numrows);
            TSXML_SetGridSettings(cell, node);
            for (size_t i = 0; i < attributes.size(); i++) {
                cell->grid->C(0, static_cast<int>(i))->text.SetText(attributes[i]->GetValue());
            }
            for (size_t i = 0; i < nodes.size(); i++) {
                TSXML_Fill(cell->grid->C(0, static_cast<int>(i + attributes.size())).get(),
                           nodes[i], attributes_too, depth + 1);
            }
        }
    }
}

TS_API Core *ts_import_xml(const char *filename, int attributes_too, const char **status) {
    wxXmlDocument xml;
    const auto path = wxString::FromUTF8(filename);
    if (!xml.Load(path) || !xml.GetRoot()) {
        *status = Utf8(_("File load error.")).c_str();
        return nullptr;
    }
    auto doc = std::make_unique<Core>();
    doc->root = Core::NewRoot(1, 1);
    auto *cell = doc->root->grid->cells[0].get();
    TSXML_Fill(cell, xml.GetRoot(), attributes_too != 0, cell->Depth());
    if (!cell->HasText() && cell->grid) {
        auto child = std::move(doc->root->grid->cells[0]);
        doc->root = std::move(child);
        doc->root->parent = nullptr;
    }
    doc->InitCellSelect(nullptr, 1, 1);
    doc->UpdateLayout();
    *status = Utf8(wxEmptyString).c_str();
    return doc.release();
}
'''
s += "\n} // namespace treesheets\n"
cap.write_text(s)

core = p / "lib/core.dart"
s = core.read_text()
needle = "final _tutorial = _lib"
if s.count(needle) != 1:
    raise RuntimeError("Could not locate Dart FFI declarations")
decl = """final _importXml = _lib.lookupFunction<
    Pointer Function(Pointer<Utf8>, Int32, Pointer<Pointer<Utf8>>),
    Pointer Function(Pointer<Utf8>, int, Pointer<Pointer<Utf8>>)
  >('ts_import_xml');
"""
s = s.replace(needle, decl + needle)
needle = "  // The tutorial in language (such as de_DE), or else in English."
if s.count(needle) != 1:
    raise RuntimeError("Could not locate Sheet factory methods")
method = """  // Imports the original TreeSheets XML format as a new document.
  static (Sheet?, String) importXml(String filename, [bool attributesToo = false]) => using((arena) {
    _start();
    final status = arena<Pointer<Utf8>>();
    final doc = _importXml(filename.toNativeUtf8(allocator: arena),
        attributesToo ? 1 : 0, status);
    return (doc == nullptr ? null : Sheet._(doc, '', 'Imported XML'),
        status.value.toDartString());
  });

"""
s = s.replace(needle, method + needle)
core.write_text(s)

main = p / "lib/main.dart"
s = main.read_text()
needle = "  void _new() => _show(Sheet.create(3, 3));"
if s.count(needle) != 1:
    raise RuntimeError("Could not locate main.dart _new()")
method = """  Future<void> _importXml() async {
    try {
      final file = await openFile(
        acceptedTypeGroups: [const XTypeGroup(label: 'TreeSheets XML', extensions: ['xml'])],
      );
      if (file == null) return;
      final (imported, status) = Sheet.importXml(file.path);
      if (imported == null) {
        if (mounted) _redraw(status.isEmpty ? 'XML import failed' : status);
      } else {
        _show(imported, 'Imported ' + file.name);
      }
    } catch (e) {
      if (mounted) _redraw('XML import failed: $e');
    }
  }

"""
s = s.replace(needle, method + needle)
needle = "              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),"
if s.count(needle) != 1:
    raise RuntimeError("Could not locate app menu Search item")
s = s.replace(needle, "              MenuItemButton(onPressed: _importXml, child: const Text('Import XML…')),\n" + needle)
main.write_text(s)
print("XML import patch applied.")
