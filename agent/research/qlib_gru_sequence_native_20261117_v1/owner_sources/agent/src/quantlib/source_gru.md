# Source GRU statistical adapter (local extension)

Source: Microsoft Qlib, MIT, commit
`54355232463878d2eebb91fe0ee5fa7fa1f5976c`,
`examples/benchmarks/GRU/workflow_config_gru_Alpha158.yaml` and
`qlib/contrib/model/pytorch_gru_ts.py`. The flat `pytorch_gru.py` is not this
configuration's owner. Archived source and MIT notice live in
`research/qlib_gru_sequence_native_20261117_v1/references`.

Preserved: FilterCol selects twenty Alpha158 fields in original Alpha158 column
order (not YAML list order); twenty historical session slots; robust training
median and (MAD+1e-12)*1.4826 with clipping +/-3 and model-only NaN-to-zero;
cross-sectional average percentile label ranks `(rank-.5)*3.46`; GRU20x64,
two layers, zero dropout, final time step into a linear head; Adam2e-4, MSE,
gradient value clipping3; batch800; shuffled training and nonshuffled validation,
both dropping incomplete batches; train evaluation uses the shuffled loader;
equal mean of full-batch MSE; strict best validation loss, patience10, maximum
200 epochs, restore best parameters; inference includes all remainder rows.
The head preserves the sample axis at N=1, repairing source `.squeeze()`'s scalar
edge case. Source labels are close[t+2]/close[t+1]-1, not two-day holding returns.

Local adaptations: fixed-US495 data and native registry feature semantics,
cached float32 features and float64 normalizer statistics, existing eligibility,
price-only/no-dividend labels and event guards, monthly rolling24-month fits
rather than fixed China2008-2020 splits; exact sequence history contract from
`session_sequence_learning.md`, date-major sample order, seed0, deterministic
Torch2.6.0 CPU/two threads/zero loader workers. Optional Torch is not installed or
imported by the rest of quantlib. The caller supplies the pinned backend. The
research launcher reads an existing local cache without changing that environment.

The adapter computes forecasts only. Successful tests, validation loss,
checkpoints, group indices, artifact registration or a model's source reputation
cannot establish stock alpha or account returns. Actual native FA gates, duplicate
checks and conditional native cash-account evidence remain required. Do not
change source fields, direction, architecture, labels, rounds or windows after
economic/predictive results. Save/load checkpoints are trusted local artifacts.
