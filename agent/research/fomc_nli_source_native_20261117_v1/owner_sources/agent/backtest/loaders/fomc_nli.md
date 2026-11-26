# Frozen policy-stance NLI input extension

This is a local input module, not upstream official functionality or a proven
trading strategy. `src.quantlib.frozen_nli` loads the public ungated
`MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` revision
`9086d78af18a62546cf05a768934d291684d6309` (2023-03-22). Its generic MNLI/XNLI
model card does not establish financial accuracy, training provenance validation
or historical feed delivery. Safetensors, exact source hashes, CPU FP32 and
strict trainable-state loading are required. One original int64 position buffer
is verified as exact arange before modern Transformers regenerates it.

The restricted native SentencePiece adapter follows Transformers v4.19.0's slow
DebertaV2Tokenizer with pinned false lowercasing/punctuation splitting and empty
SentencePiece options. It encodes pieces then maps piece IDs, rejects embedded
model special tokens, and builds `[CLS] premise [SEP] hypothesis [SEP]`.
The original tokenizer reference is Apache-2.0, copyright Microsoft/HuggingFace:
https://github.com/huggingface/transformers/blob/v4.19.0/src/transformers/models/deberta_v2/tokenization_deberta_v2.py
The reference is read, not executed. This avoids silently using Transformers5's
different tokenizer backend. This adapter and current model runtime are not a
certification of original hardware or arbitrary tokenizer options.

Every ordinary-text token is retained in nonoverlapping 192-token blocks.
Three fixed monetary-policy hypotheses use softmax of their entailment logits
across hypotheses, not softmax across NLI classes. Document scores weight blocks
by actual premise token counts. This full-document adaptation is local.

`fomc_nli` binds classification hashes to original Federal Reserve text parsed
by unchanged `fomc_text.statement_text`, enforces release+1h and the model
revision+1h bound, then selects the latest statement at actual XNYS month-end
close with at most90 calendar days of age. Invalid latest records cannot rescue
older classifications. Common macro state is not replicated across stocks to
invent Registry/FA IC. Supported native SignalEngine/account/actualbench evidence
would follow only after pre-frozen input support gates pass.

`fomc_nli_source_native_20261117_v1` passes six synthetic semantic probes but
fails historical input support: 42 known decisions, 38 hawkish, four neutral,
zero dovish versus at least six required per directional state. A September2024
statement explicitly lowering the policy rate still receives a hawkish full-text
argmax; policy rate and balance-sheet directions can also differ. This fixed
classifier/aggregation does not establish reliable historical policy stance.
No prompts, blocks or budgets were rescued, and no accounts/benches were run.
No native profitability, accepted stock alpha or independent OOS is claimed.
