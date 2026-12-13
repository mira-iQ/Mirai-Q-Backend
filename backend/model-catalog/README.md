# Mirai-Q model catalog

The backend serves only models listed here, and only when the entry is complete
and approved. Model weights are downloaded directly from Hugging Face; this API
returns metadata and a pinned resolve URL.

The default catalog is intentionally empty. Do not add placeholder repository
IDs, revisions, sizes or checksums. For every model:

1. Read the model card and license; confirm redistribution and use terms.
2. Pin an immutable commit SHA for `revision` (never `main` or `latest`).
3. Record the exact `.gguf` filename, byte size and SHA-256 checksum computed
   from the downloaded artifact.
4. Verify the chat template and llama.cpp compatibility.
5. Set `status` to `approved` only after review.

Required fields per entry:

```json
{
  "id": "miraiq-tutor-1b-q4",
  "name": "Mirai-Q Tutor Small",
  "format": "gguf",
  "runtime": "llama.cpp",
  "hf_repo": "publisher/repository",
  "revision": "40-character-commit-sha",
  "filename": "model-q4_k_m.gguf",
  "size_bytes": 950000000,
  "sha256": "64-character-lowercase-hex",
  "license": "apache-2.0",
  "license_url": "https://huggingface.co/publisher/repository",
  "chat_template_id": "verified-template-id",
  "recommended_context": 4096,
  "min_ram_bytes": 5000000000,
  "model_card_url": "https://huggingface.co/publisher/repository",
  "languages": ["en"],
  "limitations": ["May be outdated"],
  "status": "approved"
}
```

Entries are rejected when `status` is not `approved`, the revision is not a
lowercase hex commit, the checksum is not 64 hex characters, the filename is not
a plain `.gguf` name, or any URL is not HTTPS.
