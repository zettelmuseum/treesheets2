# Restore the original TreeSheets XML importer in the headless Android core.
# wxXml is a base-only wxWidgets component; it does not enable or link the GUI.
cmake = p.parent / "CMakeLists.txt"
cs = cmake.read_text()
gui_option = '    set(wxUSE_GUI OFF CACHE BOOL "" FORCE)'
if cs.count(gui_option) != 1:
    raise RuntimeError("Could not locate core-only wxWidgets options")
cs = cs.replace(gui_option, gui_option + '\n    set(wxUSE_EXPAT builtin CACHE STRING "" FORCE)\n    set(wxUSE_XML ON CACHE BOOL "" FORCE)')
link_old = "target_link_libraries(TreeSheetsCore PRIVATE wx::base monocypher unibreak)"
if cs.count(link_old) != 1:
    raise RuntimeError("Could not locate TreeSheetsCore link libraries")
cs = cs.replace(link_old, "target_link_libraries(TreeSheetsCore PRIVATE wx::base wx::xml monocypher unibreak)")
cmake.write_text(cs)

# wx/xml/xml.h must be included at file scope, before main.cpp opens struct treesheets.
stdafx = p.parent / "src/stdafx.h"
s = stdafx.read_text()
marker = "#include <wx/wx.h>"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate wx base header in stdafx.h")
s = s.replace(marker, marker + "\n#if wxUSE_XML\n    #include <wx/xml/xml.h>\n#endif")
stdafx.write_text(s)

# Port the original desktop System::FillXML implementation into Core. This is the same
# TreeSheets parser, including rich-text runs, cell attributes, grid settings and both modes.
core = p.parent / "src/core.h"
s = core.read_text()
marker = "    void UpdateLayout() override {"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate Core::UpdateLayout")
helpers = "    // <run> elements inside a TreeSheets <cell> are styled text, not sub-cells.\n    static bool IsRunNode(wxXmlNode *node, wxXmlNode *child) {\n        return node->GetName() == \"cell\" && child->GetType() == wxXML_ELEMENT_NODE &&\n               child->GetName() == \"run\";\n    }\n\n    static int GetXMLNodes(wxXmlNode *node, vector<wxXmlNode *> &nodes,\n                           vector<wxXmlAttribute *> *const attributes = nullptr,\n                           bool attributestoo = false) {\n        for (auto *child = node->GetChildren(); child != nullptr; child = child->GetNext()) {\n            if (child->GetType() == wxXML_ELEMENT_NODE && !IsRunNode(node, child)) {\n                nodes.push_back(child);\n            }\n        }\n        if (attributestoo && attributes != nullptr) {\n            for (auto *attribute = node->GetAttributes(); attribute != nullptr;\n                 attribute = attribute->GetNext()) {\n                attributes->push_back(attribute);\n            }\n        }\n        return nodes.size() + (attributes != nullptr ? attributes->size() : 0);\n    }\n\n    static uint ParseColorAttribute(wxXmlNode *node, const wxString &name, uint def) {\n        unsigned long color = 0;\n        return node->GetAttribute(name, wxEmptyString).ToULong(&color, 0) ? static_cast<uint>(color)\n                                                                         : def;\n    }\n\n    // Text with <run> elements keeps whitespace positions, since they matter at run boundaries.\n    static void FillXMLRichText(Text &text, wxXmlNode *node) {\n        vector<wxXmlNode *> parts;\n        for (auto *child = node->GetChildren(); child != nullptr; child = child->GetNext()) {\n            auto type = child->GetType();\n            if (type == wxXML_TEXT_NODE || type == wxXML_CDATA_SECTION_NODE ||\n                IsRunNode(node, child)) {\n                parts.push_back(child);\n            } else if (type == wxXML_ELEMENT_NODE) {\n                break;  // what follows are sub-cells, and the indentation in front of them\n            }\n        }\n        loopv(i, parts) {\n            auto *part = parts[i];\n            if (part->GetType() == wxXML_ELEMENT_NODE) {\n                auto content = part->GetNodeContent();\n                if (content.IsEmpty()) { continue; }\n                TextRun r;\n                r.start = static_cast<int>(text.t.Len());\n                r.len = static_cast<int>(content.Len());\n                r.stylebits = wxAtoi(part->GetAttribute(\"stylebits\", \"0\"));\n                r.hascolor = part->HasAttribute(\"colorfg\");\n                r.color = ParseColorAttribute(part, \"colorfg\", 0) & 0xFFFFFF;\n                text.t.Append(content);\n                text.runs.v.push_back(r);\n            } else {\n                auto content = part->GetContent();\n                // Whatever text follows the last run is padded by the exporter.\n                if (i + 1 == parts.size()) { content.Trim(); }\n                text.t.Append(content);\n            }\n        }\n    }\n\n    // depth is at least that of c, and also counts the elements that only nest in c.\n    static void FillXML(Cell *c, wxXmlNode *node, bool attributestoo, int depth) {\n        auto hasruns = false;\n        if (node->GetName() == \"cell\") {\n            for (auto *child = node->GetChildren(); child != nullptr; child = child->GetNext()) {\n                if (IsRunNode(node, child)) { hasruns = true; }\n            }\n        }\n        if (hasruns) {\n            FillXMLRichText(c->text, node);\n        } else {\n            const auto &words = wxStringTokenize(node->GetType() == wxXML_ELEMENT_NODE\n                                                     ? node->GetNodeContent()\n                                                     : node->GetContent());\n            loop(i, words.GetCount()) {\n                if (!c->text.t.IsEmpty()) { c->text.t.Append(L' '); }\n                c->text.t.Append(words[i]);\n            }\n        }\n        Text::FilterControls(c->text.t);\n\n        if (node->GetName() == \"cell\") {\n            c->text.relsize = -wxAtoi(node->GetAttribute(\"relsize\", \"0\"));\n            c->text.stylebits = wxAtoi(node->GetAttribute(\"stylebits\", \"0\"));\n            c->cellcolor = ParseColorAttribute(node, \"colorbg\", g_cellcolor_default);\n            c->textcolor = ParseColorAttribute(node, \"colorfg\", g_textcolor_default);\n            c->celltype = wxAtoi(node->GetAttribute(\"type\", \"0\"));\n            c->note = node->GetAttribute(\"note\");\n            c->SyncFormula();\n            auto align = wxAtoi(node->GetAttribute(\"align\", \"0\"));\n            c->textalign =\n                align >= TEXTALIGN_AUTO && align <= TEXTALIGN_RIGHT ? align : TEXTALIGN_AUTO;\n            auto valign = wxAtoi(node->GetAttribute(\"valign\", \"0\"));\n            c->vertalign =\n                valign >= VERTALIGN_AUTO && valign <= VERTALIGN_BOTTOM ? valign : VERTALIGN_AUTO;\n        }\n        c->text.runs.Normalize(c->text.stylebits);\n\n        vector<wxXmlNode *> nodes;\n        vector<wxXmlAttribute *> attributes;\n        auto numrows = GetXMLNodes(node, nodes, &attributes, attributestoo);\n        if (numrows == 0 || depth >= g_max_depth) { return; }\n\n        if (nodes.size() == 1 && (c->text.t.IsEmpty() || nodes[0]->IsWhitespaceOnly()) &&\n            nodes[0]->GetName() != \"row\") {\n            FillXML(c, nodes[0], attributestoo, depth + 1);\n        } else {\n            auto allrow = node->GetName() == \"grid\";\n            for (auto *node : nodes) {\n                if (node->GetName() != \"row\") {\n                    allrow = false;\n                    break;\n                }\n            }\n            if (allrow) {\n                int desiredxs = 0;\n                loopv(i, nodes) {\n                    vector<wxXmlNode *> ins;\n                    auto xs = GetXMLNodes(nodes[i], ins);\n                    if (i == 0) {\n                        desiredxs = xs != 0 ? xs : 1;\n                        c->AddGrid(desiredxs, nodes.size());\n                        SetGridSettingsFromXML(c, node);\n                    }\n                    loop(j, desiredxs) if (ins.size() > j) {\n                        FillXML(c->grid->C(j, i).get(), ins[j], attributestoo, depth + 1);\n                    }\n                }\n            } else {\n                c->AddGrid(1, numrows);\n                SetGridSettingsFromXML(c, node);\n                loopv(i, attributes) c->grid->C(0, i)->text.SetText(attributes[i]->GetValue());\n                loopv(i, nodes)\n                    FillXML(c->grid->C(0, i + attributes.size()).get(), nodes[i], attributestoo,\n                            depth + 1);\n            }\n        }\n    }\n\n    static void SetGridSettingsFromXML(Cell *c, wxXmlNode *node) {\n        c->grid->folded = wxAtoi(node->GetAttribute(\"folded\", \"0\")) != 0;\n        c->grid->bordercolor = ParseColorAttribute(node, \"bordercolor\", g_bordercolor_default);\n        c->grid->user_grid_outer_spacing = std::clamp(\n            wxAtoi(node->GetAttribute(\"outerspacing\", wxString() << g_usergridouterspacing_default)),\n            0, g_max_grid_outer_spacing);\n    }"
s = s.replace(marker, helpers + "\n\n" + marker)
core.write_text(s)

# Expose the parser to Flutter using the existing Core C ABI.
cap = p.parent / "src/capi.h"
s = cap.read_text()
marker = "// The document of the TreeSheets file filename, or nullptr, with the reason in *status"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate ts_open section in capi.h")
ffi = """
// Imports XML using the original TreeSheets parser. attributes_too selects A_IMPXMLA behavior.
TS_API Core *ts_import_xml(const char *filename, int attributes_too, const char **status) {
    wxXmlDocument xml;
    if (!xml.Load(wxString::FromUTF8(filename)) || !xml.GetRoot()) {
        *status = Utf8(_("File load error.")).c_str();
        return nullptr;
    }
    auto doc = make_unique<Core>();
    doc->root = Core::NewRoot(1, 1);
    auto *cell = doc->root->grid->cells[0].get();
    Core::FillXML(cell, xml.GetRoot(), attributes_too != 0, cell->Depth());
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

"""
s = s.replace(marker, ffi + marker)
cap.write_text(s)

# Dart FFI binding.
core_dart = p / "lib/core.dart"
s = core_dart.read_text()
marker = "final _tutorial = _lib"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate Dart tutorial FFI declaration")
decl = """final _importXml = _lib.lookupFunction<
  Pointer Function(Pointer<Utf8>, Int32, Pointer<Pointer<Utf8>>),
  Pointer Function(Pointer<Utf8>, int, Pointer<Pointer<Utf8>>)
>('ts_import_xml');
"""
s = s.replace(marker, decl + marker)
marker = "  // The tutorial in language (such as de_DE), or else in English."
if s.count(marker) != 1:
    raise RuntimeError("Could not locate Sheet tutorial method")
method = """  // Imports the original TreeSheets XML format, optionally including XML attributes.
  static (Sheet?, String) importXml(String filename, [bool attributesToo = false]) => using((arena) {
    _start();
    final status = arena<Pointer<Utf8>>();
    final doc = _importXml(
      filename.toNativeUtf8(allocator: arena),
      attributesToo ? 1 : 0,
      status,
    );
    return (doc == nullptr ? null : Sheet._(doc, '', 'Imported XML'),
        status.value.toDartString());
  });

"""
s = s.replace(marker, method + marker)
core_dart.write_text(s)

# Two import choices mirror desktop A_IMPXML and A_IMPXMLA.
main = p / "lib/main.dart"
s = main.read_text()
marker = "  void _new() => _show(Sheet.create(3, 3));"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate main.dart _new()")
method = """  Future<void> _importXml({bool attributesToo = false}) async {
    try {
      final file = await openFile(
        acceptedTypeGroups: [const XTypeGroup(label: 'TreeSheets XML', extensions: ['xml'])],
      );
      if (file == null) return;
      final (imported, status) = Sheet.importXml(file.path, attributesToo);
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
s = s.replace(marker, method + marker)
marker = "              MenuItemButton(onPressed: _openSearch, child: const Text('Search')),"
if s.count(marker) != 1:
    raise RuntimeError("Could not locate Search menu item")
items = """              MenuItemButton(
                onPressed: () => _importXml(),
                child: const Text('Import XML…'),
              ),
              MenuItemButton(
                onPressed: () => _importXml(attributesToo: true),
                child: const Text('Import XML (including attributes)…'),
              ),
"""
s = s.replace(marker, items + marker)
main.write_text(s)
print("Original XML importer and both import modes installed.")
