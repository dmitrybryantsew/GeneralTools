# Local Embedding Server Launcher

Runs `llama-server` with an embedding GGUF model and exposes an
OpenAI-compatible `/v1/embeddings` endpoint for the Obsidian plugin's
semantic search (the `llama-server` embedding provider option).

- Default port: `8005` (8001 gpt4free, 8002 ASR, 8003 TTS, 8004 LLM chat).
- Default model: `Qwen3-Embedding-0.6B-Q8_0.gguf` from
  `Qwen/Qwen3-Embedding-0.6B-GGUF` — the exact same weights as Ollama's
  `qwen3-embedding:0.6b`, so vectors are comparable with previously indexed
  Ollama vectors.
- Default args: `--embeddings -ngl 999 -c 8192 --pooling last` — Vulkan/GPU
  default. If the GPU backend crashes (as seen with Ollama's Vulkan runner),
  change Server Args to use `-ngl 0` for CPU-only inference; the 0.6B model
  is fast on CPU too.

## Buttons

- `Check Requirements` — verifies llama-server, curl, winget, and the
  selected model file.
- `Download Model` — downloads the selected GGUF (with resume) into
  `bundled_projects/llm_models/`.
- `Start Server` / `Stop Server` — manage the llama-server process.
- `Test Embedding` — POSTs a sample request to `/v1/embeddings` and prints
  the returned vector dimensions.
- `Check Port` / `Stop Port Owner` — port hygiene (shared with other
  server plugins).

## Obsidian plugin setup

In the Obsidian plugin settings (`Knowledge Retrieval` → `Semantic
embeddings`):

1. Set Embedding provider to `Local — llama.cpp server (GeneralTools)`.
2. Endpoint: `http://127.0.0.1:8005` (default).
3. Model alias: `qwen3-embedding:0.6b` (matches `--alias` in server args).

## Vector compatibility with Ollama (verified)

The default `--alias qwen3-embedding:0.6b` intentionally matches Ollama's
model id. The Q8_0 GGUF here is byte-identical to Ollama's blob (same SHA
256 digest), and cross-backend verification showed cosine similarity
0.99999994+ for identical texts — the same embedding space.

Practical effect: vectors already indexed via Ollama's
`qwen3-embedding:0.6b` remain valid when switching the plugin to this
provider — **no re-embedding needed**, because the vector store keys rows
by model id. If you ever change the alias on either side, the model ids
must still match, or everything will need one re-embed pass.
