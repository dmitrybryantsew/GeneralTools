# Google Drive AI Conversation To Text

Converts exported Gemini / Google AI conversation JSON into readable
role-based text. The tool supports previewing the formatted conversation and
exporting it as a `.txt` file.

This tool is useful for:

- Turning Google AI conversation exports into plain text notes.
- Separating user and model messages with readable headings.
- Optionally including model thought blocks when the export contains them.

## Location

Plugin folder:

```text
app/plugins/google_drive_ai_conversation_to_text
```

Implementation file:

```text
app/plugins/google_drive_ai_conversation_to_text/plugin.py
```

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `Google Drive AI Conversation To Text`.
3. Choose the exported Gemini / Google AI JSON file.
4. Review or change the output `.txt` path.
5. Optionally enable `Include model thought blocks if present`.
6. Click `Preview`.
7. Click `Export TXT`.

When an input JSON is selected, the default output path is the same path with a
`.txt` suffix.

## Expected JSON Shape

The formatter reads:

```text
chunkedPrompt.chunks
```

Expected high-level structure:

```json
{
  "chunkedPrompt": {
    "chunks": [
      {
        "role": "user",
        "text": "User message"
      },
      {
        "role": "model",
        "parts": [
          {
            "text": "Model response"
          }
        ]
      }
    ]
  }
}
```

Model chunks can also contain thought parts:

```json
{
  "role": "model",
  "parts": [
    {
      "text": "Internal thought",
      "thought": true
    },
    {
      "text": "Final model response"
    }
  ]
}
```

The tool also recognizes `isThought: true`.

## Output Format

User messages are written as:

```text
#### User
...
```

Model responses are written as:

```text
#### Model
...
```

When thought output is enabled, thought blocks are written as:

```text
#### Model Thought
...
```

Unknown roles are formatted with their role name when text is present.

## CLI Usage

There is no standalone CLI module for this tool.

The formatting function is available in `plugin.py` as:

```python
format_gemini_json(json_data: dict, include_thoughts: bool = False) -> str
```

For headless usage, add a small CLI wrapper around that function or call it
from another script.

## Notes

- Input must be valid UTF-8 JSON.
- If `chunkedPrompt.chunks` is missing or is not a list, the formatter returns
  empty output.
- Model output prefers non-thought `parts`; if those are missing, it falls
  back to the model chunk's top-level `text`.
- Export creates parent folders for the chosen output path when needed.
