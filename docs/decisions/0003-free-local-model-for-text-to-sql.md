# 0003: A free local model for "ask your data"

**Status:** accepted

## Context
Text-to-SQL needs a language model. A hosted model needs a paid API key; the owner chose not to
pay. The real prices must also stay private.

## Options
1. Hosted API model (best accuracy, small cost, needs a key).
2. Free open-source model run locally on CPU (Qwen2.5-Coder GGUF, Apache-2.0).
3. Skip the feature.

## Decision
Option 2, behind a model-agnostic client (any OpenAI-compatible server), so a hosted model can be
swapped in with one setting.

## Consequences
- No cost, and the model only sees the question and the table layout, never prices.
- Lower and noisier accuracy: 7B scored 21/30 on the real data (95% CI 52% to 83%), 1.5B scored
  15/30. About 22 s per answer on 4 CPU cores.
- Because a model writes the SQL, a guard and a sandbox are mandatory, not optional (see
  `architecture.md`).
- The session's network allow-list had to be extended to reach Hugging Face; model files were
  checksum-verified and are not stored in the repository.
