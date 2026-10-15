# Existing local encoder artifact preflight

Date: 2026-10-15. Scope: public model files already present locally, source configuration, and lockfile metadata only. No download, provider call, model import/loading/inference, database access, product code change, or global setting change was performed.

## Result and sole proposed encoder identity

**READY for pinned artifact reuse and packaging at the static-file level. Runtime loading/inference remains unverified.**

Use this exact string as the single proposed `expected_encoder_version` value for the D1b owner to adopt:

```text
sentence-transformers/all-MiniLM-L6-v2@c9745ed1d9f207416be6d2e6f8de32d1f16199bf;sha256=338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d
```

The SHA256 identifies the canonical manifest of **all 11 observed snapshot files**, including the model card, not just the weights. It is a locally measured artifact identity, not remote attestation or evidence of which encoder produced historical database rows. D1b should own one definition; Q2 should consume it and this same manifest. This preflight does not stamp rows or change the producer contract.

## Actual paths and revision evidence

- Existing cache root: `C:\Users\owner\.cache\huggingface\hub\models--sentence-transformers--all-MiniLM-L6-v2`.
- Existing artifact directory: `C:\Users\owner\.cache\huggingface\hub\models--sentence-transformers--all-MiniLM-L6-v2\snapshots\c9745ed1d9f207416be6d2e6f8de32d1f16199bf`.
- Public repository identity inferred from cache namespace and model card: `sentence-transformers/all-MiniLM-L6-v2`.
- `refs/main` contains exactly `c9745ed1d9f207416be6d2e6f8de32d1f16199bf` (40 bytes; SHA256 `edb692c300dcf5dd2a56116221d7613e9d360b6f0be22bc3e02e040e095b135b`). The matching snapshot directory exists. Remote origin/commit authenticity was not checked.
- All 11 snapshot files are regular files with no symbolic-link/reparse-point target. Snapshot and cache directories are not symbolic links. `blobs/` exists and is empty: there is no blob indirection to preserve or resolve. Package file bytes directly with relative directory layout intact.
- `.no_exist/<revision>/` contains zero-byte negative-cache markers for optional lookup names; those are cache bookkeeping, not model payload, and are excluded from the manifest.
- The targeted legacy cache paths under `.cache\torch\sentence_transformers\sentence-transformers_all-MiniLM-L6-v2` and `.cache\sentence_transformers\sentence-transformers_all-MiniLM-L6-v2` are absent. No broader user-profile search was performed.

## Source and dependency evidence

Source read: `X:\Projects\Hyperion\backend\src\hyperion\catalog\embedder.py` and the matching file in `X:\Projects\Hyperion-worktrees\private-release`. Both have SHA256 `0d75428f0adf2659bee95388eb604eab9584e880403d44eff3ec6728ec9da7bd`.

Both use `_MODEL_NAME = "all-MiniLM-L6-v2"`, construct `SentenceTransformer(_MODEL_NAME)` without a revision, explicit local directory, cache override, or local-only argument, and encode `name + space + tags` with `normalize_embeddings=True`. The existing short model name is therefore not sufficient to enforce this pinned identity or guarantee offline behavior. No cache-path override was found in the scoped backend source, scripts, or infrastructure text search. Environment variables and secret configuration were not enumerated or read; actual process cache overrides remain unknown.

`backend/uv.lock` in both checkouts has SHA256 `3384263443375af2e4875e23550c2721083568a04fee3299c4ba31cdf802ec37` and pins:

| Dependency | Locked version |
|---|---|
| sentence-transformers | 5.4.1 |
| transformers | 5.5.4 |
| huggingface-hub | 1.11.0 |
| torch | 2.11.0 |
| tokenizers | 0.22.2 |
| safetensors | 0.7.0 |

These are lockfile observations, not evidence of installed packages. Targeted `Normalize.py` paths in the two checkout Windows `.venv` directories and `C:\Python313\Lib\site-packages` are absent. No environment installation or synchronization was attempted. The reviewed integration HEAD `7527a851ff3a826fd7f7de7c62b0c91167df9252` was supplied by the coordinator; a read-only `git rev-parse` here was denied by filesystem permissions, so this report independently attests file hashes rather than that HEAD.

## Exact manifest

Total: **11 files, 91,578,367 bytes**. The complete observed snapshot below is the packaging payload; preserve all files even if a loader can choose between `tokenizer.json` and `vocab.txt`.

| Relative path | Bytes | SHA256 |
|---|---:|---|
| `1_Pooling/config.json` | 190 | `4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23` |
| `README.md` | 10,454 | `7dfc82496ec33f906b5b0d6750c1e2397da6530c74d1ae3568c55bc2739125e7` |
| `config.json` | 612 | `953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41` |
| `config_sentence_transformers.json` | 116 | `061ca9d39661d6c6d6de5ba27f79a1cd5770ea247f8d46412a68a498dc5ac9f3` |
| `model.safetensors` | 90,868,376 | `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db` |
| `modules.json` | 349 | `84e40c8e006c9b1d6c122e02cba9b02458120b5fb0c87b746c41e0207cf642cf` |
| `sentence_bert_config.json` | 53 | `fc1993fde0a95c24ec6c022539d41cf6e2f7c9721e5415d6fb6897472a9cd4b7` |
| `special_tokens_map.json` | 112 | `303df45a03609e4ead04bc3dc1536d0ab19b5358db685b6f3da123d05ec200e3` |
| `tokenizer.json` | 466,247 | `be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037` |
| `tokenizer_config.json` | 350 | `acb92769e8195aabd29b7b2137a9e6d6e25c476a4f15aa4355c233426c61576b` |
| `vocab.txt` | 231,508 | `07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3` |

Canonical-manifest algorithm: sort paths lexicographically by their case-sensitive relative POSIX form; for each path append lowercase SHA256, two ASCII spaces, relative path, and one LF. Encode as UTF-8 without BOM, retaining the final LF. Hash that complete byte string with SHA256. The resulting manifest digest is `338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d`. Sizes are separately checked and are not part of canonical digest text.

## Metadata and bounded structural checks

- `config.json`: `BertModel`, `model_type=bert`, six hidden layers, hidden size 384, 12 attention heads, intermediate size 1536, 512 position embeddings, vocabulary 30,522. Its historical `_name_or_path` is `nreimers/MiniLM-L6-H384-uncased`; this is base-model metadata, not an alternative requested encoder.
- `modules.json`: Transformer at root, Pooling at `1_Pooling`, Normalize at `2_Normalize`. Pooling metadata declares 384 output dimensions and mean-token pooling; CLS, max, and mean-square-root pooling are false. The Normalize module is declared, but `2_Normalize/` is absent. This is consistent with a stateless Normalize module; the report does not claim the installed loader's handling has been executed or verified.
- `sentence_bert_config.json`: max sequence length 256, `do_lower_case=false`. Tokenizer metadata independently sets lowercase true, and `tokenizer.json` uses `BertNormalizer(lowercase=true)`; preserve both original configurations rather than rewriting this difference.
- Tokenizer: WordPiece + BertPreTokenizer, 30,522 vocabulary entries. All 30,522 `vocab.txt` lines match tokenizer JSON token IDs exactly. Special IDs: PAD 0, UNK 100, CLS 101, SEP 102, MASK 103. Template processing uses CLS/SEP. Tokenizer configuration reports model max length 512; sentence-transformer truncation metadata reports 256.
- Safetensors: read only the 8-byte length prefix and 11,408-byte JSON header for structural inspection; full payload was streamed separately for hashing. Header contains 104 tensors and metadata `format=pt`. Layer keys cover exactly 0 through 5. Word embedding shape is `[30522,384]`; positions `[512,384]`; first/last query matrices and pooler are `[384,384]`. Data offsets are contiguous from 0 to 90,856,960 and exactly fill the file after prefix/header. Every tensor shape and dtype byte width agrees with its data span. Float weights are F32; the position-ID tensor is I64 `[1,512]`. Total elements including that buffer: 22,713,728. Tensor values were not decoded or evaluated.
- The model card declares `license: apache-2.0` and 384-dimensional output. No standalone `LICENSE`, `NOTICE`, or `COPYING` file is present in this cache snapshot. Q2 can preserve the declaration/card but must not claim a bundled license-text file already exists or fabricate one from this check.
- `config_sentence_transformers.json` records historical producer versions 2.0.0 / transformers 4.6.1 / pytorch 1.8.1. These do not replace the application's dependency lock versions.

## Reuse instructions and evidence limits

1. D1b's sole implementation owner should adopt one identity constant and exact 384-dimensional contract, with input recipe/normalization semantics tracked separately from this artifact identity. The pure `is_embedding_verified` comparison alone does not attest that files were checked or that a row was generated by them.
2. Q2 should copy only the 11 manifest files from the exact snapshot directory into the intended artifact directory, preserve relative paths and bytes, and verify sizes and SHA256 hashes before accepting the package. Do not package `refs`, `.no_exist`, an entire user cache, or unrelated model variants. Packaging itself was not performed here.
3. A future authorized runtime check should use an explicit verified local directory and local-only loading (`local_files_only=True` where supported), with offline mode enforced in that verification process. Do not invoke the existing bare-name loader for preflight because it can resolve a moving reference or attempt network access. Keep package metadata/license records outside the 11-file payload directory if computing this exact manifest over every file.
4. After successful local loading, assert output dimension 384 and finite normalized embeddings using synthetic public text. That still would not prove historical database provenance; a producer-owned write must establish provenance at generation time. This report authorizes no database operation.
5. If any required file or expected checksum is missing at use time, treat embedding provenance as unavailable and retain a local tag-based fallback. Do not silently download, upgrade, substitute another snapshot, or mark old vectors verified merely because their shape is 384.

The finding is bounded to this observed local artifact. No claim is made about remote signatures, upstream revision contents, license completeness, runtime compatibility, numerical reproducibility across devices/libraries, historical vectors, deployment packaging, or user-specific data.
