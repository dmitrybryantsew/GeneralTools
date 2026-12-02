from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.plugin_loader import load_plugins
from app.plugins.quick_access.manager import QuickAccessManager
from app.plugins.quick_tools.manager import QuickToolsManager


class TestQuickAccessManager(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root_path = Path(self.temp_dir.name)
        self.storage_file = self.root_path / "app_data" / "quick_access.json"
        self.manager = QuickAccessManager(storage_path=self.storage_file)

        # Create test folder hierarchy
        self.folder_a = self.root_path / "ProjectAlpha"
        self.folder_a.mkdir(parents=True)
        (self.folder_a / "sub1").mkdir()
        (self.folder_a / "sub2").mkdir()
        (self.folder_a / ".git").mkdir()
        (self.folder_a / "bin").mkdir()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_add_single_folder(self) -> None:
        created = self.manager.add_folder(self.folder_a, name="Alpha", include_subfolders=False)
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].name, "Alpha")
        self.assertFalse(created[0].is_subfolder)

        folders = self.manager.load_folders()
        self.assertEqual(len(folders), 1)
        self.assertEqual(folders[0].path, str(self.folder_a.resolve()))

    def test_add_folder_with_subfolders(self) -> None:
        created = self.manager.add_folder(
            self.folder_a, name="Alpha", include_subfolders=True, max_depth=1, ignore_hidden=True
        )
        # Should create Alpha, Alpha/sub1, Alpha/sub2 (ignoring .git and bin)
        names = {f.name for f in created}
        self.assertIn("Alpha", names)
        self.assertIn("Alpha/sub1", names)
        self.assertIn("Alpha/sub2", names)
        self.assertNotIn("Alpha/.git", names)
        self.assertNotIn("Alpha/bin", names)
        self.assertEqual(len(created), 3)

    def test_edit_folder(self) -> None:
        created = self.manager.add_folder(self.folder_a, name="Alpha")
        fid = created[0].id
        success = self.manager.edit_folder(fid, name="Alpha Renamed", group="Projects")
        self.assertTrue(success)

        folders = self.manager.load_folders()
        self.assertEqual(folders[0].name, "Alpha Renamed")
        self.assertEqual(folders[0].group, "Projects")

    def test_delete_folder_with_subfolders(self) -> None:
        created = self.manager.add_folder(self.folder_a, name="Alpha", include_subfolders=True)
        root_id = created[0].id

        success = self.manager.delete_folder(root_id, delete_subfolders=True)
        self.assertTrue(success)

        folders = self.manager.load_folders()
        self.assertEqual(len(folders), 0)


class TestQuickToolsManager(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root_path = Path(self.temp_dir.name)
        self.storage_file = self.root_path / "app_data" / "quick_tools.json"
        self.manager = QuickToolsManager(storage_path=self.storage_file)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_default_tool_seeded(self) -> None:
        tools = self.manager.load_tools()
        self.assertGreaterEqual(len(tools), 1)
        mermaid = self.manager.get_tool("mermaid_diagram_exporter")
        self.assertIsNotNone(mermaid)
        self.assertEqual(mermaid.tool_type, "mermaid")

    def test_add_custom_tool(self) -> None:
        custom_tool = self.manager.add_tool(
            name="My Script",
            target_path="C:\\Scripts\\test.py",
            description="A test script",
            category="Testing",
            working_dir="C:\\Scripts",
            default_args="--flag",
            launch_mode="console",
        )
        self.assertIsNotNone(custom_tool.id)

        loaded = self.manager.get_tool("My Script")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.name, "My Script")
        self.assertEqual(loaded.category, "Testing")

    def test_edit_tool(self) -> None:
        tool = self.manager.add_tool(name="Tool1", target_path="C:\\test.exe")
        success = self.manager.edit_tool(tool.id, name="Tool1 Renamed", category="Utilities")
        self.assertTrue(success)

        updated = self.manager.get_tool(tool.id)
        self.assertEqual(updated.name, "Tool1 Renamed")
        self.assertEqual(updated.category, "Utilities")

    def test_delete_tool(self) -> None:
        tool = self.manager.add_tool(name="ToolToDelete", target_path="C:\\test.exe")
        success = self.manager.delete_tool(tool.id)
        self.assertTrue(success)
        self.assertIsNone(self.manager.get_tool(tool.id))

    def test_mermaid_invocation_resolution(self) -> None:
        tool = self.manager.get_tool("mermaid_diagram_exporter")
        self.assertIsNotNone(tool)

        # GUI invocation
        cmd_gui, args_gui, cwd_gui = self.manager.resolve_tool_invocation(tool, for_gui=True)
        self.assertTrue("MermaidDiagramExporter.Gui" in cmd_gui or "dotnet" in cmd_gui)

        # CLI invocation
        cmd_cli, args_cli, cwd_cli = self.manager.resolve_tool_invocation(
            tool, for_gui=False, extra_args=["src", "-o", "docs"]
        )
        self.assertTrue("MermaidDiagramExporter" in cmd_cli or "dotnet" in cmd_cli)
        self.assertIn("src", args_cli)
        self.assertIn("-o", args_cli)


class TestFileSplitter(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root_path = Path(self.temp_dir.name)

        # Create mock mermaid file
        self.mock_mermaid = self.root_path / "mock.md"
        mermaid_content = [
            "# Mock",
            "",
            "```mermaid",
            "classDiagram",
            "    direction LR",
            "    namespace NS1 {",
            "        class A { +int x }",
            "    }",
            "    namespace NS2 {",
            "        class B { +int y }",
            "    }",
            "    namespace NS3 {",
            "        class C { +int z }",
            "    }",
            "    A <-- B",
            "    B <-- C",
            "```",
        ]
        self.mock_mermaid.write_text("\n".join(mermaid_content), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_mermaid_split(self) -> None:
        from app.plugins.quick_access.file_splitter import FileSplitter

        out_dir = self.root_path / "chunks"
        summary = FileSplitter.split_file(
            self.mock_mermaid, output_dir=out_dir, max_chunks=3, mode="mermaid"
        )
        self.assertGreaterEqual(len(summary.chunks), 2)
        self.assertTrue(summary.index_file.exists())

        # Verify chunks have valid mermaid headers
        for chunk in summary.chunks:
            text = chunk.filepath.read_text(encoding="utf-8")
            self.assertIn("```mermaid", text)
            self.assertIn("classDiagram", text)
            self.assertTrue(text.strip().endswith("```"))


if __name__ == "__main__":
    unittest.main()
