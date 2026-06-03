# Markdown Docs To PDF

Converts every `.md` file in a documentation folder into PDFs while preserving
the source folder structure. Markdown headings are also written as real PDF
outline/bookmark entries.

This tool is useful for:

- Exporting a project docs folder into browsable PDFs.
- Mirroring nested Markdown documentation folders as PDF folders.
- Creating PDF bookmarks from Markdown headings.

## Location

Plugin folder:

```text
app/plugins/markdown_docs_to_pdf
```

CLI module:

```text
app.plugins.markdown_docs_to_pdf.cli
```

Default output root:

```text
output/GeneratedPDFFromMD
```

Default output shape:

```text
output/GeneratedPDFFromMD/<projectName>/<relative-doc-path>.pdf
```

Example:

```text
E:\Games\UnityGames\TowerDefence\docs\systems\waves.md
```

becomes:

```text
output/GeneratedPDFFromMD/TowerDefence/systems/waves.pdf
```

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `Markdown Docs To PDF`.
3. Choose the docs folder.
4. Optionally override `Project Name`.
5. Review the final output path preview.
6. Click `Convert Folder`.

The result panel lists created PDFs and any failed files.

## CLI Usage

Run commands from the repository root:

```powershell
cd H:\Common\Python\GeneralTools
```

Convert a docs folder:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.markdown_docs_to_pdf.cli "E:\Games\UnityGames\TowerDefence\docs"
```

Override the project output folder name:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.markdown_docs_to_pdf.cli "E:\Games\UnityGames\TowerDefence\docs" --project-name "TowerDefenceDocs"
```

Write under a different output root:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.markdown_docs_to_pdf.cli "E:\Games\UnityGames\TowerDefence\docs" --output-root "D:\Exports\MarkdownPDF"
```

## Project Name Rules

- If the selected folder is named `doc`, `docs`, or `documentation`, the
  project name is derived from the parent folder.
- Otherwise, the project name is derived from the selected folder name.
- Unsafe filename characters are replaced with underscores.
- The GUI and CLI both allow an explicit project name override.

## Markdown And PDF Behavior

- The converter recursively processes files ending in `.md`.
- It uses Qt's GitHub-flavored Markdown support.
- Relative image and link paths are resolved from each Markdown file's folder.
- Output pages are A4 with 18 mm margins.
- Headings become PDF outline/bookmark entries.
- Supported input encodings are tried in this order: `utf-8`, `utf-8-sig`,
  `utf-16`, `cp1251`, then UTF-8 with replacement for unreadable characters.

## Exit Codes

The CLI returns:

- `0`: conversion completed without per-file errors.
- `1`: setup or validation failed, for example missing source folder.
- `2`: conversion ran, but one or more Markdown files failed.

## Notes

- The source path must be a folder and must contain at least one `.md` file.
- Existing output files with matching paths are overwritten.
- Rendering quality depends on Qt's Markdown support; complex HTML embedded in
  Markdown may not match browser rendering exactly.
- PDF outlines are generated from Markdown heading levels.
