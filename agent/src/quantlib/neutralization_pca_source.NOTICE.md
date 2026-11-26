# PCA price-residual extension provenance

`price_pca_residuals` is a local mathematical adaptation of the QuantConnect
Tutorials price-deviation example,independently written in the existing native
neutralization module. Source repository commit:
`4a341890296f7e79e095508f06170c72ccaa629c`,Strategy Library211. The repository's
Apache2.0license and relevant original HTML are retained under
`agent/research/pca_residual_source_native_20261113_v1/references/`.

The HTML links a separately captured full embedded algorithm. Its final source
hash,source parameters and article/full-code differences are recorded in
`source_audit.json`;the Git repository license is not assumed to extend to
that external page. The embedded pure calculation is quarantined for local
arithmetic tests,never imported as the native implementation or run as an
account simulator. No copied source trading class is added to the native code.

The new function fits one admitted historical price window. Existing factor
cross-section neutralization/PCA behavior remains distinct. Fixed495-stock,
price-only andmonth-end adaptations are explicit;the calculation is not a
claim to reproduce the source's historical portfolio or Avellaneda–Lee model.
