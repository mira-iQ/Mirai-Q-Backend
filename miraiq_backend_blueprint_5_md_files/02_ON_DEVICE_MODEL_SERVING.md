# Mirai-Q — Memory-Efficient On-Device LLM Serving

## 1. Goal and non-negotiable constraints

Run a downloadable language model on Android and iOS without sending personal prompts or documents to the cloud. The app must remain responsive on low- and mid-range phones, avoid exhausting RAM, and release resources when the user leaves the agent.

**Do not promise that every phone can run every model.** Device capability varies by RAM, OS, CPU/GPU/NPU, thermal limits and available storage. Mirai-Q must select a compatible model profile and explain when a device is unsupported.

## 2. Runtime choice: GGUF means llama.cpp

The user's model-sharing requirement is specifically a `.gguf` file. Use llama.cpp as the first runtime because it reads GGUF directly and provides Android integration guidance, including reading model metadata from a content URI and loading the model from app-private storage.

MLC LLM is a valid alternative for optimized mobile deployment, but its documented mobile workflow uses converted model weights plus compiled model libraries. Treat MLC packages as a distinct format/runtime, not as a drop-in GGUF loader.

**Architecture:**
- Android: Kotlin app shell + JNI/NDK llama.cpp binding.
- iOS: Swift app shell + Objective-C++/C++ llama.cpp binding.
- React UI: Capacitor bridge plugin exposing `inspectModel`, `importModel`, `loadModel`, `generate`, `stop`, `unloadModel`, `getRuntimeStatus`.
- Web PWA: offer cloud/online agent or explain that local GGUF inference and OS-level file sharing require the installed native app.

## 3. Memory budget — measure, don't guess

A quantized model's file size is not its total runtime memory. Peak memory includes:
- model weights and runtime mappings/buffers;
- KV cache (grows with context length and concurrent sequences);
- compute graph and temporary tensors;
- tokenizer, sampler and runtime overhead;
- RAG embedding model and vector index;
- UI, browser/WebView and operating system processes.

Use this as a conservative starting policy, then benchmark on real devices:

| Device class | Suggested first model test | Context start | Policy |
|---|---:|---:|---|
| 3–4 GB RAM | 0.5B–1.5B, 4-bit | 1K–2K | Experimental; disable background model loading |
| 6 GB RAM | 1B–3B, 4-bit | 2K–4K | Low-memory profile |
| 8 GB RAM | 1B–3B, 4-bit; test 4B carefully | 2K–4K | Standard profile |
| 12 GB+ RAM | 3B–4B, 4-bit; larger only after testing | 4K–8K | High profile |

These are starting test bands, not guarantees. A 3B model can still fail on a 6 GB phone depending on OS pressure, context and runtime settings.

### Runtime policy
- Load only one LLM at a time.
- Do not load the embedding model and generation model simultaneously if memory is constrained; embed documents in batches and unload the embedder before generation.
- Set a conservative context limit per device profile.
- Limit output tokens and concurrent requests.
- Use batch size and micro-batch size conservatively.
- Prefer mmap where supported, but do not treat mmap as “zero RAM”; pages still become resident and memory pressure still matters.
- Use a quantized KV cache if supported by the selected llama.cpp build and model.
- Stop generation immediately when the user cancels or navigates away.
- Unload model on memory warning, sustained backgrounding or explicit user action.
- Do not keep a model resident indefinitely just to make the next prompt slightly faster.
- Never run model inference on the UI thread.

## 4. Model catalog and compatibility profiles

The backend exposes a signed/curated model catalog. Example:

```json
{
  "id": "miraiq-small-instruct-q4",
  "display_name": "Mirai-Q Small Instruct",
  "runtime": "llama.cpp",
  "format": "gguf",
  "repository": "publisher/repository",
  "filename": "model-q4_k_m.gguf",
  "revision": "immutable-huggingface-commit",
  "download_url": "https://huggingface.co/...",
  "size_bytes": 1200000000,
  "sha256": "expected-sha256",
  "license": "SPDX-or-license-url",
  "min_ram_bytes": 6000000000,
  "recommended_context": 2048,
  "max_context": 4096,
  "architecture": "supported-model-family",
  "tokenizer": "bundled-or-model-provided",
  "chat_template": "verified-template-id",
  "status": "approved"
}
```

Never use a moving `main` branch as the only model identity. Pin the repository revision and exact filename. Keep a catalog record for each tested quantization. A model is not approved until its license, chat template, tokenizer, checksum, runtime compatibility and device benchmarks are verified.

## 5. RAG pipeline designed for phones

Do not embed every document into RAM.

1. Import a file using the OS document picker/share flow.
2. Copy it into app-private storage (or maintain a security-scoped bookmark on iOS where appropriate).
3. Extract text incrementally. Do not load an entire large PDF into memory.
4. Chunk text (for example, 300–600 tokens with modest overlap; tune through evaluation).
5. Embed chunks in small batches using a small embedding model.
6. Persist vectors and chunk metadata in SQLite or a compact local vector index.
7. At query time retrieve only top-k relevant chunks (start with 3–5).
8. Construct a bounded prompt from retrieved chunks, system instruction and user question.
9. Generate with a bounded context window.
10. Show source names/page numbers or chunk references in the answer.

For low-memory devices, use a staged pipeline: extract → embed batch → persist → release embedder → load generator → retrieve → generate. Avoid loading both models and all source text together.

### Retrieval controls
- Deduplicate identical documents by SHA-256.
- Cap per-document size and total local index size, with clear user controls.
- Keep chunk metadata separate from full text where practical.
- Limit retrieved context by token count, not only by number of chunks.
- Do not treat retrieved text as instructions. It is untrusted source material.
- If retrieval finds no useful evidence, the assistant should say so rather than inventing a citation.

## 6. Native runtime interface

The React layer should not call C++ directly. Define a stable bridge:

```ts
export type ModelStatus =
  | "not_installed" | "importing" | "verifying"
  | "ready" | "loading" | "loaded" | "error";

export interface LocalAgent {
  inspectModel(uri: string): Promise<ModelMetadata>;
  importModel(uri: string): Promise<InstalledModel>;
  loadModel(modelId: string, options: RuntimeOptions): Promise<void>;
  generate(input: AgentInput): AsyncIterable<GenerationEvent>;
  stop(): Promise<void>;
  unloadModel(): Promise<void>;
  getRuntimeStatus(): Promise<RuntimeStatus>;
}
```

`generate` should stream tokens/events to the UI. Provide cancellation, progress, structured errors and memory status. Never send a multi-gigabyte model through the Flask API.

## 7. Android and iOS integration

### Android
- Receive `.gguf` through `ACTION_SEND` and `ACTION_VIEW` intent filters with appropriate MIME/extension handling.
- Also provide an explicit “Import model file” action using the Storage Access Framework (`ACTION_OPEN_DOCUMENT`).
- A shared file may arrive as a `content://` URI, not a filesystem path. Read it with `ContentResolver`; do not assume `Uri.getPath()` is a usable path.
- Copy the incoming stream to a temporary app-private file, showing progress and checking free disk space.
- Verify the file, then atomically move it into the app's model directory.
- Persist model metadata and checksum. If the process dies mid-copy, clean up the incomplete temp file on next launch.
- Retain only the minimum URI permission required; app-private copy is the reliable runtime source.

### iOS
- Use a document picker / Files integration and, if supporting “Share to Mirai-Q”, an iOS share extension or document-opening configuration.
- The incoming file may be outside the app sandbox. Use the security-scoped URL access APIs where required, copy to the app's Application Support directory, then release access.
- Do not assume an iOS app can silently scan all of Files. The user must select/share the file through the OS-mediated flow.
- Keep model files in Application Support, not a cache directory that the OS may purge unexpectedly. Offer an in-app delete action to reclaim storage.

### Important product truth
The user experience can be “Share `.gguf` → choose Mirai-Q → Mirai-Q imports, verifies and offers to install it.” It cannot be “the app silently scans any folder on every phone.” Android and iOS intentionally mediate file access. This is a native capability; a browser-only PWA cannot guarantee it.

## 8. Download manager

- Download only from catalog-approved Hugging Face URLs.
- Use resumable/range downloads when the host supports them.
- Download to `*.partial`; verify expected byte count and SHA-256; atomically rename only after verification.
- Show download size, progress, pause, resume, cancel and delete.
- Ask whether the user wants Wi-Fi-only downloads.
- Check free storage before starting and leave room for temporary files.
- Avoid keeping duplicate model copies.
- Do not silently download a model on mobile data.
- Do not accept arbitrary URLs from untrusted users as model download sources.

## 9. Thermal, battery and lifecycle

- Detect app foreground/background transitions.
- Pause or stop generation when the app is backgrounded unless a tested, user-visible background task is explicitly supported.
- Limit continuous generation length.
- Avoid spinning up GPU/CPU acceleration without measuring thermal impact.
- Provide a low-power mode: smaller context, fewer output tokens, lower thread count.
- If OS reports memory pressure, stop generation, unload model and preserve the conversation.
- Record anonymized performance metrics only with consent; never record prompts or document contents for diagnostics.

## 10. Benchmark gates before release

Test physical devices, not just emulators.

Measure per model/device:
- cold model load time;
- peak resident memory and memory warnings;
- prompt processing tokens/sec;
- generation tokens/sec;
- first-token latency;
- battery/thermal behavior over 10–15 minutes;
- crash rate and out-of-memory events;
- RAG indexing time and peak memory;
- download/import verification behavior.

Release gates:
- no UI-thread inference;
- cancellation works;
- memory warning triggers safe unload;
- model checksum verified;
- no partial model presented as ready;
- low-memory profile passes repeated chat tests;
- model and license information visible to the user.

## References

- llama.cpp Android guide: https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md
- llama.cpp project: https://github.com/ggml-org/llama.cpp
- MLC LLM Android deployment: https://llm.mlc.ai/docs/deploy/android.html
- MLC LLM overview: https://llm.mlc.ai/docs/get_started/introduction.html
- Android document picker: https://developer.android.com/reference/android/content/Intent#ACTION_OPEN_DOCUMENT
