# QuantRocket free learning bundle: access and scope

Checked 2026-11-03 Asia/Shanghai. **Documentation review only; NOT_ADMITTED.**
No account was created and no software was installed. No QuantRocket data or
factor result was downloaded, generated, or checked.

[QuantRocket's pricing page](https://www.quantrocket.com/pricing/) describes a
free learning bundle with daily US stock prices for **2007–2011**, including
securities that subsequently delisted. This is a provider claim, not our
independent coverage audit. It cannot provide the frozen 2004 warm-up,
2005–2006 training observations, 2012–2021 training/validation years, or
2022–2025 out-of-sample observations.

The [usage guide](https://www.quantrocket.com/docs/) describes a daily
`--learn` US-stock Zipline bundle and the history `ingest` workflow, not an
unauthenticated standalone data archive. The separate US-stock data guide
describes a security identifier, as-of-date symbol and unadjusted OHLC fields,
but we have not verified whether every one of those fields or corporate-action
events is included in the learning bundle. Historical publication/revision
times, security identity, exchange-wide completeness, delisting proceeds,
cash availability and execution remain unverified.

The [Mac installation tutorial](https://www.quantrocket.com/installation/mac/)
uses Docker Compose and recommends 8 GB for Docker. The provider's
[account page](https://www.quantrocket.com/account/) offers a license key;
the availability of this specific bundle without registering an account has
not been confirmed. A local presence check found neither a `docker` nor a
`quantrocket` executable on PATH, nor any environment variable with
`QUANTROCKET` in its name. This check does not establish whether the user has
an account, a remote deployment, or credentials elsewhere.

The provider's [terms, section 2](https://www.quantrocket.com/terms/) say its
data are for internal use and restrict redistribution; included data must be
used with additional software functionality, not solely accessed through the
software, and require a valid license. Free evaluation has its own stated
qualification exemption. The documentation reviewed here does not establish
that copying the bundle out to a standalone Vibe-Trading input for independent
reuse would be permitted. No such extraction has been attempted. A prospective
user must verify the account entitlement and applicable data terms, not assume
that a free software evaluation is an unrestricted market-data license.

This learning bundle is a lead for its five-year window, not a substitute for
the complete frozen research contract. No data source or economic gate has
been passed or failed by this review.
