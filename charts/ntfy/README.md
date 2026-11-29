# Ad Noctem Collective - ntfy Helm Chart <img src="https://raw.githubusercontent.com/binwiederhier/ntfy/9d3fc20e583564e40af5afb90233f4714fdfcb4c/web/public/static/images/pwa-512x512.png" alt="ntfy Logo" width="175" height="175" align="right" loading="lazy">

ntfy (pronounced notify) is a simple HTTP-based pub-sub notification service. It allows you to send notifications to
your phone or desktop via scripts from any computer, and/or using a REST API. It's infinitely flexible, and 100% free
software.
It delivers all of these features within a single Docker image available
on [Docker Hub](https://hub.docker.com/r/binwiederhier/ntfy).

> Head to the [ntfy GitHub Repository](https://github.com/binwiederhier/ntfy) or
> their [Website](https://ntfy.sh/) for in-depth [documentation](https://docs.ntfy.sh/)
> and [configuration guides](https://docs.ntfy.sh/config/).

## ✨ TL;DR

### Helm Repository Installation

```shell
helm repo add adnoctem https://adnoctem.github.io/charts
helm install ntfy adnoctem/ntfy --version X.Y.Z
```

### OCI Installation

```shell
helm install oci://ghcr.io/adnoctem/charts/ntfy:X.Y.Z
```

## Introduction

This chart bootstraps a
ntfy [StatefulSet](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
or [Deployment](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) on
a [Kubernetes](https://kubernetes.io) cluster using the [Helm](https://helm.sh/) package manager. For cluster networking
a [Service](https://kubernetes.io/docs/concepts/services-networking/service/)
and [Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/) manifest is also created, whereas the
Ingress needs to be explicitly enabled. Lastly the chart configures
a [PodDisruptionBudget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/) if
enabled. [RBAC manifests](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) are enabled by default.

The chart exposes [ntfy configuration](https://docs.ntfy.sh/config/) via the `ntfy` key in
Helm's _values_ and makes use of the official Docker Hub container image, although this is configurable via the Image
Parameters.

## Upgrading

### To 0.10.0 (ntfy 2.38.2 -> 2.38.3)

[ntfy 2.38.3](https://github.com/binwiederhier/ntfy/releases/tag/v2.38.3) fixes web-push requests escaping the
push-service allow-list. Endpoints are checked against the parsed URL hostname, including when sending to existing
subscriptions; disallowed stored endpoints are removed when delivery is attempted. Web-push requests no longer
follow redirects. This is a breaking chart release for clients relying on previously accepted invalid endpoints or
redirects. Use endpoints issued by supported push services and renew affected browser subscriptions.

No existing Helm values are renamed or removed. The new `ntfy.experimentalFirebaseLimit` is disabled by default.
When Firebase credentials are configured, set it to `"defaults"` or a comma-separated string such as
`"visitor-burst=5,visitor-refill=1m,topic-burst=10,topic-refill=6m"` to limit Firebase delivery for visitors without a
paid tier. Messages exceeding those limits are still published but are not sent to Firebase. Upstream describes this
as a temporary workaround for Firebase's topic fanout limits and plans to remove the option in a future release.

Back up persistent data before upgrading. An image rollback restores the security weaknesses fixed here.
Installations older than chart 0.8.0 must first follow its data-path migration guidance below.

### To 0.9.0 (ntfy 2.38.1 -> 2.38.2)

[ntfy 2.38.2](https://github.com/binwiederhier/ntfy/releases/tag/v2.38.2) fixes SMTP memory exhaustion,
topic-reservation authorization gaps and forwarded-IP spoofing that could bypass rate limits. This is a breaking
chart release because previously accepted SMTP input and reservation requests can now be rejected.
No Helm values are renamed or removed, and this release adds no database-schema migrations relative to 2.38.1.

- **Incoming email must use SMTP-standard CRLF line endings.** Update custom publishers that send bare LF lines;
  standard SMTP clients already supply CRLF. Published message bodies have their line endings normalized to LF.
- **A user tier with a reservation limit of zero now prevents reservations**, instead of treating zero as unlimited.
  Assign an appropriate positive limit to tiers whose users should reserve topics. Wildcard access entries containing
  underscores, such as `mytopic_*`, now correctly prevent users from reserving covered topics. Review existing
  reservations and access rules; this update fixes reservation creation checks, not a cleanup of previously granted access.
- **Proxy client-IP detection considers every forwarded-header line.** When `ntfy.behindProxy` is enabled, ntfy
  combines all occurrences of `ntfy.proxyForwardedHeader` (upstream default: `X-Forwarded-For`) before selecting the
  rightmost untrusted address. Check `ntfy.proxyTrustedHosts` against your proxy chain and verify that clients retain
  distinct rate-limit identities. Proxies must supply trustworthy forwarding headers and prevent direct bypass access;
  this fix does not make client-supplied headers trustworthy on their own.

The web app's configuration hash now covers only the build and browser-visible settings, avoiding unnecessary refreshes
across cluster nodes and excluding private database/S3 URLs. Firebase failure logs include more diagnostic information.

Back up persistent data before upgrading. An image rollback also restores the security weaknesses fixed here.
Installations older than chart 0.8.0 must first follow its data-path migration guidance below.

### To 0.8.0 (ntfy 2.38.0 -> 2.38.1)

[ntfy 2.38.1](https://github.com/binwiederhier/ntfy/releases/tag/v2.38.1) hardens message templates against
denial-of-service attacks and bounds resource use during S3 uploads and web-push deliveries. This is a breaking
chart release because previously accepted templates and subscription patterns can now be rejected.
No Helm values are renamed or removed.

**Migrate relative data paths before replacing the old pod.** Relative `ntfy.cache.file`, `ntfy.auth.file`,
`ntfy.attachment.cacheDir` and `ntfy.web.file` paths now resolve under `ntfy.data.rootPath` (default `/var/lib/ntfy`).
Previously, ntfy resolved them against the container's working directory, which is `/` in the official image,
so the default cache and fixture auth database were outside the PVC. Web-push-only configurations now mount the PVC too.
Absolute paths remain unchanged; ensure any absolute location you configure is backed by persistent storage.

For affected installations, quiesce publishers and other writers, make consistent SQLite backups and preserve
attachment files from the running old pod, then restore them at the corresponding paths on the PVC before upgrading.
Include the auth and web-push databases when configured; copying only a live SQLite main file can miss WAL contents.
The chart does not automatically move files out of the container layer. Without migration, the new paths start empty;
files already lost when an old pod was replaced cannot be recovered by this change. Keep the original backups for rollback.
If a custom image pin remains unchanged, restart the workload after upgrading so ntfy reloads the new data paths.

- Remove `html`, `js` and `urlquery` calls from message templates; perform any required escaping in the publisher.
  `printf` accepts plain directives only: remove explicit argument indexes and `%p`, and pass scalar values rather
  than lists or dictionaries.
- Regex patterns are limited to 1024 bytes and 5000 compiled instructions. Simplify larger patterns. Templates also
  enforce execution deadlines within individual actions and tighter limits on intermediate strings, collections,
  sequence generation and printed/JSON-encoded values; reduce oversized operations if a template fails.
- Web-push subscription limits apply to an IP prefix, including IPv6 /64 by default, rather than each address.
  Review limits for clients sharing a prefix. Delivery timeouts and network failures no longer remove subscriptions.

Back up persistent data before upgrading. This patch adds no database-schema migration relative to 2.38.0.
An image rollback also restores the security weaknesses addressed by this release.

### To 0.7.0 (ntfy 2.36.0 -> 2.38.0)

This release includes a message-template denial-of-service fix and changes UnifiedPush subscriber tracking and
rate-limit behavior. Review the [2.37.0](https://github.com/binwiederhier/ntfy/releases/tag/v2.37.0),
[2.37.1](https://github.com/binwiederhier/ntfy/releases/tag/v2.37.1) and
[2.38.0](https://github.com/binwiederhier/ntfy/releases/tag/v2.38.0) release notes before upgrading.
No Helm values are renamed or removed.

- With `ntfy.visitor.subscriberRateLimiting` enabled, a UnifiedPush topic with no subscriber activity for four
  days now returns HTTP 410 (ntfy code 41002), replacing HTTP 507. Matrix pushes reject the abandoned topic's
  pushkey. App servers should remove expired subscriptions; clients returning after that interval may need to
  register again. Subscribing, polling and an open stream count as subscriber activity; publishing does not.
- UnifiedPush traffic uses the subscriber's account quota only while the account has a tier. Otherwise it uses
  the subscriber's IP quota, including after tier removal or account deletion. Review quota assumptions in
  integrations. When a user database is configured, subscriber state now persists there across restarts.
- Ban-feed defaults now weight authentication failures (`42909`) at 2 instead of 10, and missing or abandoned
  UnifiedPush subscribers (`50701`/`41002`) at 0.05. Review ban sensitivity if you leave `ntfy.ban.weights` empty;
  explicit weights retain your configuration. Nonzero weights must be between 0.001 and 1,000,000, and a
  configured `ntfy.ban.threshold` must not exceed 1,000,000,000. Correct larger existing values before upgrading.
- Fully recovered visitor rate-limit state is discarded after roughly a minute instead of a day of inactivity.
  Update dashboards and alerts that interpret `ntfy_visitors_total` or the `visitors` stat as daily visitors.
  Idle topics without subscribers leave memory after six hours instead of sixteen; publishing recreates them
  and consumes the topic-creation allowance. Review `ntfy.visitor.topicCreationLimitBurst` and
  `ntfy.visitor.topicCreationLimitReplenish` for workloads that revisit many idle topics.
- Message templates using `replace`, `regexReplaceAll` or `join` can no longer construct unbounded strings.
  Reduce oversized intermediate results if a previously accepted template now fails.

Back up persistent SQLite files and any external PostgreSQL database before upgrading. The user database moves
from schema 10 to 11 to store topic subscriber state; the message-cache schema stays at 17. For rollback, restore
the matching pre-upgrade database backup together with the previous image/chart. The database-write slowdown
introduced in 2.37.0 is fixed in this target release. Experimental cluster options remain unexposed and disabled
by this chart, so 2.38.0's cluster-wide rate-limit sharing does not change its single-node deployment model.

### To 0.6.0 (ntfy 2.31.0 -> 2.36.0)

This is a breaking chart release because upstream changes quota enforcement and startup validation.
Review the [2.35.0](https://github.com/binwiederhier/ntfy/releases/tag/v2.35.0) and
[2.36.0](https://github.com/binwiederhier/ntfy/releases/tag/v2.36.0) release notes before upgrading:

- Daily message, email and phone-call counts now survive restarts when `ntfy.auth.file` or `ntfy.database.url`
  is configured. Without a user database they remain in memory. Each visitor has its own 24-hour period instead
  of resetting at midnight UTC; use `/v1/account`'s `stats.reset_at` when displaying the next reset.
  Existing daily counts reset once during the upgrade. Review quota settings and any automation that assumes
  a restart or midnight UTC replenishes allowances.
- Tier changes preserve usage already consumed. Tier email limits are hard caps, including a zero limit;
  the burst allowance no longer permits extra daily emails. Visitors without a tier again have a daily email
  cap of `24h / ntfy.visitor.emailLimitReplenish` (24 with the default `1h`). Adjust tiers or the refill interval
  if legitimate traffic needs a larger allowance.
- The server validates the rest of its configuration even when `ntfy.baseURL` is set or
  `ntfy.message.sizeLimit` exceeds 4K. Check startup logs and correct invalid combinations, such as incomplete
  upstream, email or web-push settings, that previously escaped validation.
- A subscription accepts at most 150 distinct topics; duplicate topic names are ignored. Split larger
  subscriptions across connections and check `ntfy.visitor.subscriptionLimit` when doing so.
- Revoking topic access or deleting a user now disconnects all affected subscriptions. Matrix push keys must
  identify valid topics. Clients must not rely on the previous authorization gaps.

Back up the PVC and any external PostgreSQL database before upgrading. ntfy migrates the message store from
schema 16 to 17 and the user store from 9 to 10. Older images may refuse the migrated schemas; plan a rollback
using the matching pre-upgrade database backup and chart version, rather than only reverting the image tag.
Servers sharing PostgreSQL must have synchronized clocks for shared daily limits.

No Helm values are renamed or removed. Keep `ntfy.listenHTTP` in single `:port` form: upstream supports multiple
HTTP listeners, but this chart's Service and container ports do not. Experimental clustering and the local admin
socket remain unexposed and disabled by this chart.

### To 0.5.0 (ntfy 2.29.0 -> 2.31.0)

[ntfy 2.31.0](https://github.com/binwiederhier/ntfy/releases/tag/v2.31.0) recovers missed messages from the cache
and adds a readiness endpoint. Pod readiness now uses `/v1/ready`; liveness and startup use `/v1/health`, so probes
also work with the web UI disabled. Custom images must provide these endpoints.

Subscriptions using `since=<message-id>` now replay other messages from the same second. Custom consumers must
deduplicate by message ID to avoid processing a notification twice. Existing chart configuration remains
compatible; back up persistent data before upgrading.

Upstream now implements experimental PostgreSQL clustering, but it is not ready for production. This chart
continues to expose single-node configuration and does not expose the experimental cluster options.

### To 0.4.1 (ntfy 2.28.0 -> 2.29.0)

[ntfy 2.29.0][release_2290] improves cache writes during publish bursts and flushes queued writes on graceful
shutdown. Existing chart values remain compatible; no configuration migration is required.

Delayed notifications now accept timezones through the `X-Timezone` header, `timezone` query parameter or JSON
field, and support RFC 3339 timestamps. These are publish-request options; no Helm value is needed.

For PostgreSQL installations, the idle-connection limit now defaults to `pool_max_conns` (10 by default).
If you need the previous two-idle-connection limit, explicitly set `pool_max_idle_conns=2` in the query string of
`ntfy.database.url`. See the [tagged database configuration reference][config_2290].

The new `experimental-cluster-*` options are reserved for future use. This chart does not expose them because
clustering is not functional in 2.29.0; setting `experimental-cluster-listen` prevents the server from starting.

### To 0.4.0 (ntfy 2.11.0 -> 2.28.0)

- `appVersion` bumped from `2.11.0` to `2.28.0`. Review the
  [upstream release notes](https://github.com/binwiederhier/ntfy/releases) for the full history; the items below are
  what's relevant to this chart's configuration.
- Fixed a bug where `ntfy.message.delayLimit` rendered the wrong config key (`message-size-limit`, duplicating
  `ntfy.message.sizeLimit`'s line, instead of `message-delay-limit`) - if you were relying on this value, it was
  never actually being applied.
- **Message title and tag size limits are now enforced (upstream 2.28.0, potentially breaking):** message titles
  over 1 KB and combined tags over 512 bytes are now rejected with HTTP 400, where neither had a limit before.
- **`ntfy.visitor.attachmentDailyBandwidthLimit` now also covers cache-replay traffic (upstream 2.28.0):** polling a
  topic without a `since` cursor replays its entire cache, and that traffic now counts against the same daily
  budget as attachment downloads - operators serving heavy pollers may need to raise this limit.
- Added support for the following upstream additions: `ntfy.database.url` (PostgreSQL support, replacing SQLite for
  message cache/auth/web-push storage when set), `ntfy.requireLogin`, `ntfy.proxyForwardedHeader` /
  `ntfy.proxyTrustedHosts`, `ntfy.auth.accessCache`, `ntfy.smtp.senderVerify`,
  `ntfy.visitor.topicCreationLimitBurst` / `ntfy.visitor.topicCreationLimitReplenish`, and a new `ntfy.ban` section
  for the fail2ban-style abuse-ban-file feature.

## Parameters

### ntfy Image parameters

| Name                | Description                                                         | Value                |
| ------------------- | ------------------------------------------------------------------- | -------------------- |
| `image.registry`    | The Docker registry to pull the image from                          | `docker.io`          |
| `image.repository`  | The registry repository to pull the image from                      | `binwiederhier/ntfy` |
| `image.tag`         | The image tag to pull                                               | `v2.38.3`            |
| `image.digest`      | The image digest to pull                                            | `""`                 |
| `image.pullPolicy`  | The Kubernetes image pull policy                                    | `IfNotPresent`       |
| `image.pullSecrets` | A list of secrets to use for pulling images from private registries | `[]`                 |

### Name overrides

| Name               | Description                                | Value |
| ------------------ | ------------------------------------------ | ----- |
| `nameOverride`     | String to partially override ntfy.fullname | `""`  |
| `fullnameOverride` | String to fully override ntfy.fullname     | `""`  |

### Workload overrides

| Name   | Description                                                            | Value         |
| ------ | ---------------------------------------------------------------------- | ------------- |
| `kind` | The kind of workload to deploy ntfy as (`StatefulSet` or `Deployment`) | `StatefulSet` |

### ntfy Configuration parameters

| Name                                         | Description                                                                                             | Value           |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------- | --------------- |
| `ntfy.baseURL`                               | The public facing URL for the service (e.g. https://ntfy.example.com)                                   | `""`            |
| `ntfy.listenHTTP`                            | Single HTTP listen address in :port form (e.g. ":8080"); multiple addresses are unsupported             | `""`            |
| `ntfy.listenHTTPS`                           | The listen address for the HTTPS server (e.g. ":443", "127.0.0.1:443") -                                | `""`            |
| `ntfy.listenUnix`                            | The path to a Unix socket to listen on (e.g. "/var/run/ntfy/ntfy.sock")                                 | `""`            |
| `ntfy.listenUnixMode`                        | The Linux permissions for the Unix socket (e.g. "0700")                                                 | `""`            |
| `ntfy.keyFile`                               | The path to a certificate key file (e.g. "/var/lib/ntfy/tls.key")                                       | `""`            |
| `ntfy.certFile`                              | The path to a certificate file (e.g. "/var/lib/ntfy/tls.crt")                                           | `""`            |
| `ntfy.firebaseKeyFile`                       | The path to a Firebase key file (e.g. "/var/lib/ntfy/key.json")                                         | `""`            |
| `ntfy.experimentalFirebaseLimit`             | Temporary Firebase delivery limits ("defaults" or a custom limit string); empty disables limits         | `""`            |
| `ntfy.behindProxy`                           | Whether or not ntfy is hosted behind a proxy                                                            | `false`         |
| `ntfy.proxyForwardedHeader`                  | The header used to identify visitors when ntfy.behindProxy is set (e.g. "X-Forwarded-For")              | `""`            |
| `ntfy.proxyTrustedHosts`                     | A comma-separated list of IP addresses, hostnames or CIDRs to remove from the forwarded                 | `""`            |
| `ntfy.keepaliveInterval`                     | Interval in which keepalive messages are sent to the client                                             | `""`            |
| `ntfy.managerInterval`                       | Interval in which the manager prunes old messages                                                       | `""`            |
| `ntfy.disallowedTopics`                      | Define topic names that are not allowed                                                                 | `[]`            |
| `ntfy.webRoot`                               | Define topic names that are not allowed                                                                 | `""`            |
| `ntfy.enableSignup`                          | Allow users to sign up via the web app or API                                                           | `false`         |
| `ntfy.enableLogin`                           | Allow users to sign in via the web app or API                                                           | `false`         |
| `ntfy.enableReservations`                    | Allow users to reserve topics                                                                           | `false`         |
| `ntfy.requireLogin`                          | Redirect users to the login page if they are not logged in, disallowing web app access without login    | `false`         |
| `ntfy.globalTopicLimit`                      | The total number of topics before the server rejects new topics                                         | `15000`         |
| `ntfy.database.url`                          | A PostgreSQL connection string (e.g. "postgres://user:pass@host:5432/ntfy")                             | `""`            |
| `ntfy.data.rootPath`                         | The root path for ntfy to store its' files                                                              | `/var/lib/ntfy` |
| `ntfy.data.pvc.size`                         | The size given to the new PVC                                                                           | `5Gi`           |
| `ntfy.data.pvc.storageClass`                 | The storageClass given to the new PVC                                                                   | `standard`      |
| `ntfy.data.pvc.reclaimPolicy`                | The resourcePolicy given to the new PVC                                                                 | `Retain`        |
| `ntfy.data.pvc.existingClaim`                | Provide the name to an existing PVC                                                                     | `""`            |
| `ntfy.cache.file`                            | SQLite cache path, relative to ntfy.data.rootPath unless absolute                                       | `cache.db`      |
| `ntfy.cache.duration`                        | The duration for which messages will be buffered before they are deleted (e.g. "12h")                   | `""`            |
| `ntfy.cache.startupQueries`                  | SQLite queries to run on database initialization (e.g. to enable WAL mode)                              | `""`            |
| `ntfy.cache.batchSize`                       | The amount of messages within a single batch (e.g. 32)                                                  | `0`             |
| `ntfy.cache.batchTimeout`                    | The timeout after which to write the batched messages to the DB (e.g. "0ms")                            | `""`            |
| `ntfy.auth.file`                             | SQLite user database path, relative to ntfy.data.rootPath unless absolute                               | `""`            |
| `ntfy.auth.defaultAccess`                    | The default access level for new users. Can be `deny-all`, `read-only` or `write-only`.                 | `""`            |
| `ntfy.auth.startupQueries`                   | SQLite queries to run on database initialization (e.g. to enable WAL mode)                              | `""`            |
| `ntfy.auth.accessCache`                      | Cache ACL/authorization decisions in memory to reduce database load                                     | `false`         |
| `ntfy.attachment.cacheDir`                   | Attachment directory, relative to ntfy.data.rootPath unless absolute                                    | `""`            |
| `ntfy.attachment.totalSizeLimit`             | The maximum total size of cacheDir (e.g. "5G")                                                          | `""`            |
| `ntfy.attachment.fileSizeLimit`              | The maximum size of a single attachment (e.g. "15M")                                                    | `""`            |
| `ntfy.attachment.expiryDuration`             | The duration after which uploaded attachments are deleted (e.g. "3h")                                   | `""`            |
| `ntfy.smtp.senderAddr`                       | The hostname:port of the SMTP server (e.g. "mail.example.com:587")                                      | `""`            |
| `ntfy.smtp.senderFrom`                       | The e-=mail address of the sender (e.g. "ntfy@example.com")                                             | `""`            |
| `ntfy.smtp.senderUser`                       | The username of the SMTP user (e.g. "ntfy@example.com")                                                 | `""`            |
| `ntfy.smtp.senderPass`                       | The password of the SMTP user (e.g. "ntfy@example.com")                                                 | `""`            |
| `ntfy.smtp.existingSecret`                   | An existing secret with a `username` and `password` key                                                 | `""`            |
| `ntfy.smtp.senderVerify`                     | Require e-mail recipient verification before an X-Email header may be used                              | `false`         |
| `ntfy.smtp.incoming.listen`                  | The IP address and port the SMTP server will listen on (e.g. ":25" or "0.0.0.0:25")                     | `""`            |
| `ntfy.smtp.incoming.domain`                  | The email domain (e.g. "example.com")                                                                   | `""`            |
| `ntfy.smtp.incoming.addrPrefix`              | Optional prefix to prevent spam. If set to "ntfy-" for example,                                         | `""`            |
| `ntfy.web.publicKey`                         | is the generated VAPID public key, (e.g. "AA...")                                                       | `""`            |
| `ntfy.web.privateKey`                        | is the generated VAPID private key, (e.g. "AA...")                                                      | `""`            |
| `ntfy.web.existingSecret`                    | An existing secret with a `privateKey` and `publicKey` a                                                | `""`            |
| `ntfy.web.file`                              | Web-push database path, relative to ntfy.data.rootPath unless absolute                                  | `""`            |
| `ntfy.web.emailAddress`                      | is the admin email address send to the push provider, (e.g. "sysadmin@example.com")                     | `""`            |
| `ntfy.web.startupQueries`                    | SQLite queries to run on database initialization (e.g. to enable WAL mode)                              | `""`            |
| `ntfy.twilio.accountSID`                     | is the Twilio account SID, (e.g. "AC12345beefbeef67890beefbeef122586")                                  | `""`            |
| `ntfy.twilio.token`                          | is the Twilio authentication token, (e.g. "ThisIsAnAuthenticationToken")                                | `""`            |
| `ntfy.twilio.existingSecret`                 | An existing secret containing a `accountSID` and `token` key                                            | `""`            |
| `ntfy.twilio.phoneNumber`                    | The outgoing Twilio phone number (e.g. "+18775132586")                                                  | `""`            |
| `ntfy.twilio.verifyService`                  | Twilio verify service SID (e.g. "VA12345beefbeef67890beefbeef122586")                                   | `""`            |
| `ntfy.upstream.baseURL`                      | The base URL of the upstream server, should be "https://ntfy.sh"                                        | `""`            |
| `ntfy.upstream.accessToken`                  | the token used to authenticate with the upstream APNS server                                            | `""`            |
| `ntfy.upstream.existingSecret`               | A existing Secret containing a `token` key                                                              | `""`            |
| `ntfy.message.sizeLimit`                     | The maximum size of a message body (e.g. "4k")                                                          | `""`            |
| `ntfy.message.delayLimit`                    | The maximum delay of a message when using the "Delay" header (e.g. "12h")                               | `""`            |
| `ntfy.visitor.subscriptionLimit`             | The number of subscriptions per visitor (IP address)                                                    | `30`            |
| `ntfy.visitor.requestLimitBurst`             | The initial bucket of requests each visitor has (e.g. "60")                                             | `60`            |
| `ntfy.visitor.requestLimitReplenish`         | The rate at which the bucket is refilled (e.g. "5s")                                                    | `5s`            |
| `ntfy.visitor.requestLimitExemptHosts`       | A comma-separated list of hostnames, IPs or CIDRs to be                                                 | `""`            |
| `ntfy.visitor.messageDailyLimit`             | Hard message limit per visitor's own 24-hour period; zero leaves only request rate limits               | `15000`         |
| `ntfy.visitor.emailLimitBurst`               | The initial bucket of emails each visitor has (e.g. "60")                                               | `16`            |
| `ntfy.visitor.emailLimitReplenish`           | Email refill interval; also limits untiered daily emails to 24h divided by this interval                | `1h`            |
| `ntfy.visitor.attachmentTotalSizeLimit`      | The total storage limit used for attachments per visitor                                                | `100M`          |
| `ntfy.visitor.attachmentDailyBandwidthLimit` | The total daily attachment download/upload traffic limit per visitor                                    | `500M`          |
| `ntfy.visitor.subscriberRateLimiting`        | Whether to enable subscriber-based rate limiting                                                        | `false`         |
| `ntfy.visitor.topicCreationLimitBurst`       | The initial bucket of new-topic tokens per visitor (0 disables the limit)                               | `100`           |
| `ntfy.visitor.topicCreationLimitReplenish`   | The rate at which the new-topic token bucket is refilled (e.g. "1m")                                    | `1m`            |
| `ntfy.ban.file`                              | The file abusive IPs are appended to - leave empty to disable; its directory must exist and be writable | `""`            |
| `ntfy.ban.window`                            | The rolling window over which weighted strikes are counted, per visitor (e.g. "1m")                     | `""`            |
| `ntfy.ban.threshold`                         | Weighted strikes per window before a ban (maximum 1000000000; 0 uses the upstream default)              | `0`             |
| `ntfy.ban.weights`                           | Strike weights as KEY:WEIGHT (e.g. "42909:2", "50701:0.05"); use 0 or weights from 0.001 to 1000000     | `[]`            |
| `ntfy.stripe.secretKey`                      | The key used for the Stripe API communication                                                           | `""`            |
| `ntfy.stripe.webhookKey`                     | The webhook key used for the Stripe API communication                                                   | `""`            |
| `ntfy.stripe.existingSecret`                 | An existing secret containing a `secretKey` and `weboohKey` keys                                        | `""`            |
| `ntfy.stripe.billingContact`                 | is an email address or site displayed in the "Upgrade tier" dialog to let people reach                  | `""`            |
| `ntfy.metrics.enabled`                       | enables the /metrics endpoint for the ntfy server                                                       | `false`         |
| `ntfy.metrics.listenHTTP`                    | exposes the metrics endpoint via a dedicated [IP]:port. If set, this option                             | `""`            |
| `ntfy.metrics.profileListenHTTP`             | If enabled, ntfy will listen on a dedicated listen IP/port                                              | `""`            |
| `ntfy.log.level`                             | One of "trace", "debug", "info" (default), "warn" or "error"                                            | `info`          |
| `ntfy.log.levelOverrides`                    | lets you override the log level if certain fields match                                                 | `""`            |
| `ntfy.log.format`                            | One of "text" (default) or "json"                                                                       | `text`          |
| `ntfy.log.file`                              | The filename to write logs to. If this is not set, ntfy logs to stderr                                  | `""`            |

### ConfigMap parameters

| Name                    | Description                             | Value |
| ----------------------- | --------------------------------------- | ----- |
| `configMap.annotations` | Annotations for the ConfigMap resource  | `{}`  |
| `configMap.labels`      | Extra Labels for the ConfigMap resource | `{}`  |

### Common Secret parameters

| Name                 | Description                                                        | Value |
| -------------------- | ------------------------------------------------------------------ | ----- |
| `secret.annotations` | Common annotations for the SMTP, HIBP, Admin and Database secrets  | `{}`  |
| `secret.labels`      | Common extra labels for the SMTP, HIBP, Admin and Database secrets | `{}`  |

### Ingress parameters

| Name                  | Description                                         | Value   |
| --------------------- | --------------------------------------------------- | ------- |
| `ingress.enabled`     | Whether to enable Ingress                           | `false` |
| `ingress.className`   | The IngressClass to use for the pod's ingress       | `""`    |
| `ingress.whitelist`   | A comma-separated list of IP addresses to whitelist | `""`    |
| `ingress.annotations` | Annotations for the Ingress resource                | `{}`    |
| `ingress.tls`         | A list of hostnames and secret names to use for TLS | `[]`    |
| `ingress.hosts`       | A list of hosts for the Ingress resource            | `[]`    |

### Service parameters

| Name                               | Description                                                                             | Value       |
| ---------------------------------- | --------------------------------------------------------------------------------------- | ----------- |
| `service.type`                     | The type of service to create                                                           | `ClusterIP` |
| `service.nodePort`                 | The Node port to use on the service                                                     | `30080`     |
| `service.extraPorts`               | Extra ports to add to the service                                                       | `[]`        |
| `service.annotations`              | Annotations for the service resource                                                    | `{}`        |
| `service.labels`                   | Labels for the service resource                                                         | `{}`        |
| `service.externalTrafficPolicy`    | The external traffic policy for the service                                             | `Cluster`   |
| `service.internalTrafficPolicy`    | The internal traffic policy for the service                                             | `Cluster`   |
| `service.clusterIP`                | Define a static cluster IP for the service                                              | `""`        |
| `service.loadBalancerIP`           | Set the Load Balancer IP                                                                | `""`        |
| `service.loadBalancerClass`        | Define Load Balancer class if service type is `LoadBalancer` (optional, cloud specific) | `""`        |
| `service.loadBalancerSourceRanges` | Service Load Balancer source ranges                                                     | `[]`        |
| `service.externalIPs`              | Service External IPs                                                                    | `[]`        |
| `service.sessionAffinity`          | Session Affinity for Kubernetes service, can be "None" or "ClientIP"                    | `None`      |
| `service.sessionAffinityConfig`    | Additional settings for the sessionAffinity                                             | `{}`        |
| `service.ipFamilyPolicy`           | The ipFamilyPolicy                                                                      | `{}`        |
| `service.ports.http`               | The port to use on the service for HTTP traffic                                         | `8080`      |
| `service.ports.https`              | The port to use on the service for HTTPS traffic in case ntfy.listenHTTPS is active.    | `8443`      |

### RBAC parameters

| Name          | Description                      | Value  |
| ------------- | -------------------------------- | ------ |
| `rbac.create` | Whether to create RBAC resources | `true` |
| `rbac.rules`  | Extra rules to add to the Role   | `[]`   |

### Service Account parameters

| Name                         | Description                                                            | Value   |
| ---------------------------- | ---------------------------------------------------------------------- | ------- |
| `serviceAccount.create`      | Whether a service account should be created                            | `true`  |
| `serviceAccount.automount`   | Whether to automount the service account token                         | `false` |
| `serviceAccount.annotations` | Annotations to add to the service account                              | `{}`    |
| `serviceAccount.name`        | A custom name for the service account, otherwise ntfy.fullname is used | `""`    |
| `serviceAccount.secrets`     | A list of secrets mountable by this service account                    | `[]`    |

### Liveness Probe parameters

| Name                                | Description                                                 | Value   |
| ----------------------------------- | ----------------------------------------------------------- | ------- |
| `livenessProbe.enabled`             | Enable or disable the use of liveness probes                | `false` |
| `livenessProbe.initialDelaySeconds` | Configure the initial delay seconds for the liveness probe  | `5`     |
| `livenessProbe.timeoutSeconds`      | Configure the initial delay seconds for the liveness probe  | `1`     |
| `livenessProbe.periodSeconds`       | Configure the seconds for each period of the liveness probe | `10`    |
| `livenessProbe.successThreshold`    | Configure the success threshold for the liveness probe      | `1`     |
| `livenessProbe.failureThreshold`    | Configure the failure threshold for the liveness probe      | `10`    |

### Readiness Probe parameters

| Name                                 | Description                                                  | Value   |
| ------------------------------------ | ------------------------------------------------------------ | ------- |
| `readinessProbe.enabled`             | Enable or disable the use of readiness probes                | `false` |
| `readinessProbe.initialDelaySeconds` | Configure the initial delay seconds for the readiness probe  | `5`     |
| `readinessProbe.timeoutSeconds`      | Configure the initial delay seconds for the readiness probe  | `1`     |
| `readinessProbe.periodSeconds`       | Configure the seconds for each period of the readiness probe | `10`    |
| `readinessProbe.successThreshold`    | Configure the success threshold for the readiness probe      | `1`     |
| `readinessProbe.failureThreshold`    | Configure the failure threshold for the readiness probe      | `3`     |

### Startup Probe parameters

| Name                               | Description                                                | Value   |
| ---------------------------------- | ---------------------------------------------------------- | ------- |
| `startupProbe.enabled`             | Enable or disable the use of readiness probes              | `false` |
| `startupProbe.initialDelaySeconds` | Configure the initial delay seconds for the startup probe  | `5`     |
| `startupProbe.timeoutSeconds`      | Configure the initial delay seconds for the startup probe  | `1`     |
| `startupProbe.periodSeconds`       | Configure the seconds for each period of the startup probe | `10`    |
| `startupProbe.successThreshold`    | Configure the success threshold for the startup probe      | `1`     |
| `startupProbe.failureThreshold`    | Configure the failure threshold for the startup probe      | `10`    |

### PodDisruptionBudget parameters

| Name                               | Description                                           | Value  |
| ---------------------------------- | ----------------------------------------------------- | ------ |
| `podDisruptionBudget.enabled`      | Enable the pod disruption budget                      | `true` |
| `podDisruptionBudget.minAvailable` | The minimum amount of pods which need to be available | `1`    |

### Pod settings

| Name                | Description                                    | Value |
| ------------------- | ---------------------------------------------- | ----- |
| `resources`         | The resource limits/requests for the ntfy pod  | `{}`  |
| `volumes`           | Define volumes for the ntfy pod                | `[]`  |
| `volumeMounts`      | Define volumeMounts for the ntfy pod           | `[]`  |
| `initContainers`    | Define initContainers for the main ntfy server | `[]`  |
| `nodeSelector`      | Node labels for pod assignment                 | `{}`  |
| `tolerations`       | Tolerations for pod assignment                 | `[]`  |
| `affinity`          | Affinity for pod assignment                    | `{}`  |
| `strategy`          | Specify a deployment strategy for the ntfy pod | `{}`  |
| `podAnnotations`    | Extra annotations for the ntfy pod             | `{}`  |
| `podLabels`         | Extra labels for the ntfy pod                  | `{}`  |
| `priorityClassName` | The name of an existing PriorityClass          | `""`  |

### Security context settings

| Name                 | Description                                | Value |
| -------------------- | ------------------------------------------ | ----- |
| `podSecurityContext` | Security context settings for the ntfy pod | `{}`  |
| `securityContext`    | General security context settings for      | `{}`  |

<!-- Upgrade references -->

[release_2290]: https://github.com/binwiederhier/ntfy/releases/tag/v2.29.0
[config_2290]: https://github.com/binwiederhier/ntfy/blob/v2.29.0/docs/config.md#database-options
