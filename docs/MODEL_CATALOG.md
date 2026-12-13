# Model catalog

The catalog tells clients which GGUF models are approved for download. The
backend never downloads, hosts or proxies model weights.

## Trust model

The frontend must not download an arbitrary repository or file supplied by a
user. `GET /api/v1/models/catalog` serves only entries from the operator-owned
JSON file at `MODEL_CATALOG_PATH` that pass every validation check.

The default `backend/model-catalog/catalog.json` is intentionally empty. Never
ship placeholder repository IDs, revisions, checksums, licenses or RAM
requirements — an empty catalog is correct until a model has been verified.

## Validation (fail closed)

An entry is served only when all of the following hold:

- `status` is exactly `approved`.
- `format` is `gguf` and `runtime` is `llama.cpp` when present.
- `revision` is a lowercase hexadecimal commit SHA (7–64 chars); mutable names
  such as `main` or `latest` are rejected.
- `sha256` is exactly 64 lowercase hexadecimal characters.
- `filename` is a plain `.gguf` name with no path separators or traversal.
- `hf_repo` has the `owner/repository` shape.
- `license_url` and `model_card_url` are HTTPS URLs with a host.
- Sizes and context limits are positive integers; context is bounded.
- `id`, `name`, `license` and `chat_template_id` are present.

Unknown fields are not returned. Invalid entries are skipped and logged; a
malformed or missing file produces an empty catalog rather than an error.

## Adding a model

1. Read the model card, license and use restrictions; confirm the license
   permits the intended distribution and use.
2. Choose an immutable commit revision. Do not use `main` or `latest`.
3. Download the exact `.gguf` file and record its byte size and SHA-256.
4. Verify the architecture, tokenizer, chat template and llama.cpp version.
5. Record minimum/recommended RAM and a tested context limit honestly.
6. Add the entry to `backend/model-catalog/catalog.json` and set `status` to
   `approved` only after review.
7. Keep approval date, reviewer and source notes in your internal records.

See `backend/model-catalog/README.md` for the field template.

## Client download requirements

- Download over HTTPS from the returned `resolve_url` (pinned revision).
- Stream to a `.partial` file; resume only when the server supports byte ranges
  and the partial file matches the same artifact.
- Verify exact byte size and SHA-256 before installing.
- Atomically rename the verified file into app-private storage.
- Check free space before downloading; clean up cancelled or crashed transfers.
- Respect a Wi-Fi-only preference where offered.
- Never embed Hugging Face access tokens in the app for gated repositories.

## Chat templates and instructions

Model weights stay unchanged. The verified chat template is referenced by
`chat_template_id`; the Mirai-Q system instruction is a versioned asset supplied
at inference time and is never baked into the GGUF.

Retrieved documents are untrusted evidence, not instructions. The assistant
should cite sources, refuse to invent quotations or page numbers, and clearly
state when the local materials do not answer the question.
