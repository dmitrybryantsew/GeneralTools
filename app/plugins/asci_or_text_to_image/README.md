# Ascii Or Text To Image

Embeds the external `AsciOrTextToImage` project inside the GeneralTools UI.
It dynamically loads image generator functions from the external project's
`main.py` and builds a form for each template.

This tool is useful for:

- Generating image cards from existing `create_*` template functions.
- Editing template parameters without opening the external project directly.
- Reusing the external project's own virtualenv dependencies.

## Location

Plugin folder:

```text
app/plugins/asci_or_text_to_image
```

Default external project path:

```text
E:\Programming\PythonProjects\AsciOrTextToImage
```

Expected external entry file:

```text
E:\Programming\PythonProjects\AsciOrTextToImage\main.py
```

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `Ascii Or Text To Image`.
3. Confirm or browse to the external project path.
4. Click `Load Templates`.
5. Pick a template from the `Template` dropdown.
6. Edit the generated parameter fields.
7. Optionally set `Output File`.
8. Click `Generate Image`.

Relative output paths are resolved inside the external project folder.

## Template Discovery

The plugin loads `main.py` from the selected external project and finds
functions that:

- Start with `create_`.
- Are defined directly in that loaded module.

Each function parameter becomes a UI field:

- `int` defaults become numeric spin boxes.
- Long or multiline string defaults become multiline text boxes.
- Other values become single-line text boxes.

The optional top-level `Output File` field overrides the template's
`output_path` argument.

## Current Templates

The current external project exposes these templates:

```text
create_valentine_card(output_path, main_message, sender_name, resepient_name, extra_text, background_color, text_color, heart_color, width, height)
create_boot_birthday_card(output_path, greeting, sender_name, background_color, text_color, ascii_color, width, height)
create_alexey_birthday_card(output_path, background_color, text_color, width, height)
create_alexey_jail_card(output_path, sender_name, background_color, text_color, ascii_color, heart_color, width, height)
create_dreed_card(output_path, width, height)
```

This list can change when `main.py` in the external project changes. Click
`Load Templates` to refresh it.

## Dependencies

The plugin can add the external project's local site-packages path to
`sys.path` when this folder exists:

```text
E:\Programming\PythonProjects\AsciOrTextToImage\venv\Lib\site-packages
```

Install or repair dependencies in the external project if template loading or
generation fails due to missing Python packages.

## CLI Usage

There is no standalone CLI module for this wrapper.

For headless usage, call the external project's own functions directly from
that project, or add a CLI to the external project and keep this wrapper as the
GUI layer.

## Notes

- The plugin executes the external `main.py` module when loading templates.
- Generation errors are shown as message boxes and do not currently produce a
  detailed log panel.
- The plugin does not validate color strings or template-specific parameters
  before calling the selected function.
- `Open Project Folder` opens the selected external project path.
