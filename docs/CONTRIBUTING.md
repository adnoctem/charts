# Ad Noctem Collective - `helm` Repository Contributing Guidelines

Contributions are welcome via GitHub's Pull Requests. This document outlines the process to help get your contribution
accepted.

Start with the [Architecture][architecture] for the repository layout and chart release flow. Participation follows
the [Code of Conduct][conduct]; report suspected vulnerabilities privately using the [Security Policy][security].

## ⚒️ Building

The project uses the `Make` build tool with targets defined in the projects top-level [`Makefile`](../Makefile). The
file includes a debug mode that will print usage information for each `make` target when the variable `PRINT_HELP=y` is
defined. It will not execute any commands, but solely print the information so no actions will be taken on your machine.

Before running _any_ other target you should run the `tools-check` target which will look for all executables required
to operate the project locally. If any of the required executables are not found the `make` will let you know.

The hostname setup used by `make env` and `make prune` also requires an installed [libsh][libsh]. Export `LIBSH_DIR`
using the path printed by its installer; it must point to the directory containing `lib.sh`. `make tools-check`
does not check this dependency. The hostname script confirms edits and uses sudo when the host file is not writable.
Installing published charts does not require libsh.

Install [Carto](https://github.com/adnoctem/gopskit/tree/main/cmd/carto) on your `PATH`, for example in
`~/.local/bin`, using GOpsKit v1.4.1 or newer for namespace management, apply wait/timeout settings and corrected
settings-relative path resolution.
The [release assets](https://github.com/adnoctem/gopskit/releases) include Linux amd64/arm64 tarballs and SHA-256
checksums. `make tools-check` reports whether the executable is present; Make does not download or install tools.
Helm is still required for chart development and packaging.
Bootstrap also requires [Mike Farah's yq v4](https://github.com/mikefarah/yq) to read the pinned Traefik chart
repository and version from the backbone. It is included in `make tools-check` and available on the CI runner.

After you have all the necessary tools installed you will want to generate a TLS certificate authority to issue local
TLS certificates for your applications' Ingress manifests. To this you can run:

```shell
make secrets
```

This will create a new `secrets` directory in the project root and fill the directory with a `Kustomization.yaml`, a
TLS certificate as well as a private key, and a CSR (we won't need this). You will need to set up your browser to trust
this CA certificate to avoid TLS issues. For Google Chrome this can be done by navigating to the settings, then
under `Privacy and security > Security > Manage certificates > Authorities` click `Import` and select the generated
certificate.

These files will also be reused when setting up the development environment. Said environment is facilitated
through `kind` and can be created with:

```shell
make env
```

The [kind configuration](../config/k8s/cluster/kind-config.yaml) pins every node to Kubernetes 1.36.4 by image digest,
using the image published with [kind v0.33.0](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0).
Use kind v0.33.0 for this configuration. Carto's [backbone file](../config/k8s/backbone.yaml) declares the controller
charts, repositories, versions and managed namespaces, so no manual `helm repo add` or namespace setup is required.
Renovate tracks the backbone chart versions and the node images.
Node image updates stay within Kubernetes 1.36; before changing that range in [`renovate.json`](../renovate.json),
check the controllers' supported Kubernetes versions. Changing the image pin only affects newly created clusters.

Bootstrap uses Carto to apply [cert-manager](https://cert-manager.io/docs/installation/helm/) followed by
[Traefik](https://github.com/traefik/traefik-helm-chart). Each apply reconciles the explicitly declared namespaces and
waits for release readiness, including Jobs and cert-manager's startup API check. It then applies the local CA Secret
and waits for the `development-issuer` ClusterIssuer to be ready.
Before applying Traefik, Make reconciles its CRDs from the exact chart repository and version in the backbone.
Helm does not update existing CRDs on upgrade. Following the
[upstream upgrade procedure](https://github.com/traefik/traefik-helm-chart/tree/v43.0.0#upgrading), this uses server-side
apply with conflict takeover so the pinned schemas replace older definitions in the development cluster. CRD changes
are outside Helm's atomic rollback; after a failed upgrade, correct the configuration and reapply. This permits an
existing Traefik 42.4.2 development environment to upgrade to chart 43.0.0 (Traefik 3.8.0) without recreation.
Gateway API remains disabled and its CRDs are not installed.
Traefik runs one replica on the `ingress-ready` control-plane node, exposing host ports 80 and 443 through kind's
existing port mappings. HTTP redirects to HTTPS; cert-manager issues certificates from the CA in `secrets/`.
Use `ingressClassName: traefik` on development Ingresses. Traefik's Kubernetes CRD provider supports middleware
references, while the Gateway API and NGINX compatibility providers are disabled.

Traefik handles WebSocket upgrades natively; fixtures do not need nginx connection/timeout annotations.
The development HTTPS entrypoint has no response-write deadline so HTTP streams such as ntfy subscriptions can
remain open. Validate Uptime Kuma's WebSocket connection and ntfy's streaming reconnect behavior during browser tests.

Most charts' fixtures include the
[annotations to request TLS certificates](https://cert-manager.io/docs/usage/ingress/) from `development-issuer`.
The ingress fixtures use the `traefik` class. `make env` also adds the hostnames defined in
[`scripts/hosts.sh`](../scripts/hosts.sh) to `/etc/hosts`, with confirmation and sudo when required.

For a cluster created with the old ingress-nginx/cert-manager 1.13 setup, recreate the disposable environment using
`make prune` followed by `make env`. This deletes workloads and cluster-local data; preserve anything you still need
first. The CA files in `secrets/` are retained, so there is no need to regenerate or re-trust the CA. Do not apply the
new bootstrap over the old environment: it does not remove the old nginx release, and cert-manager
[recommends upgrading one minor version at a time](https://cert-manager.io/docs/installation/upgrade/).

After initial creation, use `make cluster-bootstrap` to reapply the infrastructure to the existing development cluster.
This target does not edit `/etc/hosts` or require libsh. Bootstrap explicitly targets the
`kind-<checkout-directory-basename>-charts` context. `make env` creates the cluster, bootstraps it, then configures
hostnames, including when Make runs with parallel jobs.

Make runs Carto from the repository root, passing the [settings file](../config/k8s/carto.yaml), backbone and values
directory explicitly through `CONFIG_K8S_DIR`. This avoids personal Carto configuration and working-directory changes.
Settings select the development environment and a five-minute Helm timeout with Job waiting
enabled. Controller values live under [`config/k8s/charts`](../config/k8s/charts); these are configuration for upstream
charts, separate from this repository's published charts. Carto only manages namespaces listed in `backbone.yaml`;
a chart's `namespace` field alone never creates one. Removing a declaration does not delete a namespace.

Carto uses standard Helm release records, so existing Traefik/cert-manager releases with the same names and namespaces
can be adopted without reinstalling. Reapplying performs a Helm upgrade even when values have not changed. A failed
Helm operation uses atomic rollback; namespace changes, Traefik CRDs and the separately applied CA/issuer are outside
that rollback.
`carto render` outputs merged values, not Kubernetes manifests; continue using Helm for manifest rendering.

The [development workflow](../.github/workflows/development.yaml) downloads a pinned Carto release, verifies its
checksum, and bootstraps then reapplies this infrastructure in a disposable kind cluster. It uses a fresh local CA
and installs Glance's networking fixture to verify certificate issuance, HTTP-to-HTTPS redirection and HTTPS routing
with CA verification. Requests use `curl --resolve`, without editing the runner's hosts file. Renovate tracks the CI
Carto version as well as the backbone chart versions. This smoke test complements the chart-specific browser checks
above; it does not exercise application setup, WebSocket sessions or long-lived subscriptions.

When developing new charts the [`Makefile`](../Makefile) provides a couple of handy targets to `template`, `install`
or `dry-install` any chart. To run them you might execute something like this:

```shell
make template CHART=charts/paperless-ngx VALUES=ci/test-values.yaml RELEASE_NAME=paperless-override
```

Take a look at each target's output with `PRINT_HELP=y` set for more in-depth information.

Updates to the `values.schema.json` and the `README.md` can be performed with the `make gen` target:

```shell
make gen CHART=charts/paperless-ngx
```

If you have made a general change like a stylistic one for the chart `README` or any change which might affect multiple
charts at a time you might want to regenerate the `values.schema.json` and `README.md` files and re-build all charts.
This can be achieved with the `all` target:

```shell
make all
```

When you're done and want to delete the cluster as well as the hostnames inserted in your `/etc/hosts` you might
run the `prune` target which will revert these changes for you.

```shell
make prune
```

## ℹ️ Commit Message Format

This specification is inspired by and supersedes the **AngularJS commit message format**.

We have very precise rules over how our Git commit messages must be formatted.
This format leads to **easier to read commit history**.

Each commit message consists of a **header**, a **body**, and a **footer**.

```text
<header>
<BLANK LINE>
<body>
<BLANK LINE>
<footer>
```

The `header` is mandatory and must conform to the [Commit Message Header](#commit-header) format.

The `body` is mandatory for all commits except for those of type "docs".
When the body is present it must be at least 20 characters long and must conform to
the [Commit Message Body](#commit-body) format.

The `footer` is optional. The [Commit Message Footer](#commit-footer) format describes what the footer is used for and
the structure it must have.

### <a name="commit-header"></a>Commit Message Header

```text
<type>(<scope>): <short summary>
  │       │             │
  │       │             └─⫸ Summary in present tense. Not capitalized. No period at the end.
  │       │
  │       └─⫸ Commit Scope: charts|make|scripts|docs
  │
  └─⫸ Commit Type: build|ci|docs|feat|fix|perf|refactor|test
```

The `<type>` and `<summary>` fields are mandatory, the `(<scope>)` field is optional.

#### Type

Must be one of the following:

- **feat**: New features
- **fix**: bugfixes
- **docs**: Documentation changes
- **refactor**: Code changes which neither add features nor fix bugs
- **test**: Adding tests or improving upon existing tests
- **chore**: Miscellaneous maintenance tasks which can generally be ignored
- **build**: Changes or improvements to the build tool or to the projects dependencies (_supported Scopes_: `make`)
- **ci**: Changes to CI configuration files and scripts (_supported Scopes_: `actions`)

#### Scopes

The following is the list of supported scopes:

- `charts` - Changes affecting a multitude of charts at once
- `charts/*` - Changes affecting single charts
- `k8s` - Changes to Kubernetes manifests (development setup)
- `make` - Changes affecting the Make-based build tool
- `scripts` - Changes to scripts
- `config` - Changes to configuration files

#### Summary

Use the summary field to provide a succinct description of the change:

- use the imperative, present tense: "change" not "changed" nor "changes"
- don't capitalize the first letter
- no dot (.) at the end

#### <a name="commit-body"></a>Commit Message Body

Just as in the summary, use the imperative, present tense: "fix" not "fixed" nor "fixes".

Explain the motivation for the change in the commit message body. This commit message should explain _why_ you are
making the change.
You can include a comparison of the previous behavior with the new behavior in order to illustrate the impact of the
change.

#### <a name="commit-footer"></a>Commit Message Footer

The footer can contain information about breaking changes and deprecations and is also the place to reference GitHub
issues, Jira tickets, and other PRs that this commit closes or is related to.
For example:

```text
BREAKING CHANGE: <breaking change summary>
<BLANK LINE>
<breaking change description + migration instructions>
<BLANK LINE>
<BLANK LINE>
Fixes #<issue number>
```

or

```text
DEPRECATED: <what is deprecated>
<BLANK LINE>
<deprecation description + recommended update path>
<BLANK LINE>
<BLANK LINE>
Closes #<pr number>
```

Breaking Change section should start with the phrase "BREAKING CHANGE: " followed by a summary of the breaking change, a
blank line, and a detailed description of the breaking change that also includes migration instructions.

Similarly, a Deprecation section should start with "DEPRECATED: " followed by a short description of what is deprecated,
a blank line, and a detailed description of the deprecation that also mentions the recommended update path.

#### Revert commits

If the commit reverts a previous commit, it should begin with `revert:`, followed by the header of the reverted commit.

The content of the commit message body should contain:

- information about the SHA of the commit being reverted in the following format: `This reverts commit <SHA>`,
- a clear description of the reason for reverting the commit message.

## 🏗️ Chart Design Principles

These apply to new charts going forward. Existing charts that don't yet follow them will be brought in line
individually, in their own PRs — don't retrofit them as a side effect of unrelated work.

### Mirror the existing charts

Use a neighboring chart as the starting point for `.helmignore`, `Chart.yaml` and `README.md`. Preserve the existing
field order, annotation conventions, logo presentation, installation sections and generated parameter tables;
adapt the application-specific content instead of introducing a new layout or toolchain. Keep end-user chart documentation
in its `README.md`, including detailed configuration references, so it is published on Artifact Hub. Development
notices belong exclusively in `docs/`, as described below. Add the chart to
the root README's overview using the same logo, version columns and reference-style links as the surrounding entries.
Use the existing `make gen` and chart-testing workflows, with additional `ci/*-values.yaml` fixtures where needed.

### One resource per file

Each `templates/*.yaml` file should render exactly one Kubernetes resource, named after that resource's kind in
`camelCase` (`configmap.yaml`, `deployment.yaml`, `statefulset.yaml`, `pvc.yaml`, `svc.yaml`, `ingress.yaml`, `pdb.yaml`,
`rbac.yaml`, `serviceaccount.yaml`). The one exception is when a chart genuinely needs to render **more than one
resource of the same kind** — in that case, combine them into a single file and pluralize the filename
(`secrets.yaml` for multiple `Secret` resources, for example), separated by `---` document markers. Don't create
`secret-admin.yaml`, `secret-smtp.yaml`, etc. as separate files for the same resource kind.

Shared template logic that isn't a resource on its own (label helpers, a reusable pod spec included by both
`deployment.yaml` and `statefulset.yaml`, name-generation helpers) goes in a `_`-prefixed partial
(`_helpers.tpl`, `_podSpec.tpl`) — the leading underscore keeps Helm from attempting to render it as its own
manifest.

### Prefer dedicated `values.yaml` fields over `extraEnvVars`

An `extraEnvVars`-style generic passthrough field is a valid escape hatch, but it isn't a substitute for actually
modeling a chart's configuration surface. For a new chart, the goal is to expose **every environment variable the
upstream application supports** as its own documented, typed `values.yaml` field, grouped sensibly (`database.*`,
`redis.*`, `smtp.*`, `auth.<provider>.*`, and so on) — not to reach for `extraEnvVars` as a shortcut past the
less-common settings.

This matters because these charts are meant to be genuinely high-quality references, not thin wrappers that punt
config modeling to the end user. A dedicated field gets a `## @param` description, a sensible default, schema
validation, and shows up in the generated README's parameter tables — none of which `extraEnvVars` gets you.

If a small number of settings genuinely can't reasonably get a dedicated field in a chart's first version (an
upstream integration so obscure it isn't worth a whole values section yet, for example), `extraEnvVars` is fine as
a deliberate, documented exception — not a default. Note explicitly in the chart's README which upstream settings
are only reachable that way, and why, so a future pass has a clear list of what's left to model properly rather
than an unexplained gap.

### Separate end-user and development documentation

A chart's `README.md` is exclusively for end users: installation, configuration, operational limitations, upgrades,
backup/persistence behavior and generated parameter tables. Development commands, fixture coverage, CI-specific
image choices, maintainer notes and implementation handoffs belong **only in the repository's `docs/` directory**.
Use the chart-specific development section below for chart workflows and test prerequisites. Larger development
plans can have their own document under `docs/`; do not ship them as extra documentation files inside a chart.

### Keep application responsibilities in the container

Charts configure and deploy the supported container interface. Use native environment variables, Secret references
and application configuration files rendered in ConfigMaps or Secrets. Preserve the image's entrypoint and startup
logic; do not add runtime JavaScript helpers, shell wrappers or credential-processing scripts to the chart.
Application regression tests and API smoke-test programs belong in the container project, not in chart-specific
Helm test pods or additional test harnesses. Use the existing chart-testing workflow and `ci/*-values.yaml` fixtures
for chart validation.

If our own image needs enhancements, describe them in a `docs/` handoff for the container maintainer. Follow that
project's existing shell scripts and shared libraries when implementing startup, secrets or diagnostic behavior.
Expose only functionality the released image actually supports; record user-facing limitations in the chart README.
For a separately versioned container project, `appVersion` tracks that container release, and the README also states
the bundled upstream application version.

### Workloads, persistence and Secrets

File-backed storage does not inherently require a StatefulSet. Choose a suitable default workload; a single-replica
Deployment with a PVC and `Recreate` strategy is appropriate for SQLite. When both Deployment and StatefulSet are
supported, share their pod specification in `_podSpec.tpl`, keeping resource-kind-specific fields and update
strategies in the correct manifests. Use a governing headless Service for StatefulSets where needed.

Model persistence, existing claims and retention explicitly. Prevent unsafe configurations such as multiple SQLite
writers or overlapping SQLite Deployment rollouts. Explain backups, claim retention and backend/workload migration
in end-user documentation. Offer existing Secret references for production credentials; do not duplicate a database
subchart's generated passwords or read Secrets with Helm `lookup` just to reconstruct connection strings. Application
credential normalization belongs in the container or its native configuration interface.

### Optional database subcharts

Follow neighboring charts for optional Bitnami dependencies under `oci://registry-1.docker.io/bitnamicharts`.
The Helm dependency repository is distinct from the container image repository. Keep the self-contained application
backend as the default when appropriate (SQLite for LHCI), make backend selection unambiguous, and reject conflicting
subchart/external database settings. Resolve names, service ports and Secret keys consistently with the dependency,
including overrides.

Provide an external database path suitable for CNPG or another database operator; that is our preferred production
setup. Subcharts are a convenience. Explain image availability and licensing limitations prominently in the end-user
README, as Paperless does. Verify actual image availability and compatibility instead of assuming a historical tag,
`latest`, or a different vendor's image is interchangeable. Keep any approved CI-only archived-image overrides in
`ci/*-values.yaml`, with their rationale in `docs/`, rather than changing production defaults for the sake of CI.

### Exercise the chart API in CI values

`ci/test-values.yaml` should be an expansive, runnable development configuration, not a minimal readiness smoke test.
Use `paperless-ngx` and `linkwarden` as examples. Exercise meaningful non-default settings across the chart's API:
application options, authentication, persistence, ingress/TLS, Services, probes, resources, security contexts,
service accounts, scheduling, metadata, disruption budgets and supported environment/volume extensions.

For alternative backends or workload types, add separate, independently installable fixtures such as
`ci/mysql-values.yaml` and `ci/postgresql-values.yaml`. Chart-testing installs each file separately; a fixture must not
rely on values or resources from another fixture. Distribute mutually exclusive configurations across the fixtures
rather than enabling incompatible features together. Vary ports, names and Secret keys where possible to catch
hard-coded assumptions. Prefer real settings and resource references to commented-out examples or lists of defaults.

Fixtures should work in chart-testing's clean kind environment without production credentials, paid services or
operator-managed resources that CI does not create. Ingress/TLS manifests can use the repository's development
hostnames and issuer; controller reconciliation and browser testing happen on the bootstrapped development cluster.
A plain CI cluster can still validate their manifests without requiring Traefik or cert-manager to be installed.
Do not turn a fixture into an application test program or add a provisioning harness just to cover an external resource.
Document remaining manual cases (existing PVCs/Secrets, operator integration, private registries, external load balancers)
in the chart-specific development section, including prerequisites and the limits of automated coverage.

## 🧪 Chart-specific development

Keep each chart's maintainer workflow, fixture descriptions and development notices here. End users should find
all deployment and operational guidance in the chart README, without having to read this section.

### Activepieces (`activepieces`)

Run `helm dependency update charts/activepieces` before rendering or linting. The `ci/test-values.yaml` fixture
uses PostgreSQL and Redis with fixed subchart names matching the app's connection settings, independent of the
release name. It exercises the background migration URL using the same local database role (no statement timeout),
audit retention with cleanup paused, code-prewarm exclusion, ingress, persistence and startup/readiness probes.
The fixture's 60-second flow timeout derives a 165-second pod termination grace period. Check the default (705),
custom flow timeouts and explicit grace overrides for both workload kinds, including invalid fractional/negative values.
For upgrade checks, compare encryption/JWT Secret data and verify previously encrypted content remains readable;
chart-managed credentials use live Secret lookup only during connected Helm operations. Test explicit values and
existing-Secret references separately. Allow time for draining plus replacement startup when testing shutdown.
The fixture gives PostgreSQL a 1 GiB memory limit: the subchart's small default can be OOM-killed while importing
the official piece metadata catalog. Check database restarts after startup, not just the app's first ready probe.
Cache prewarming is not enabled by the fixture. Database credentials are development-only.

The fixture pins archived `bitnamilegacy/postgresql:16.4.0-debian-12-r14` and
`bitnamilegacy/redis:7.2.5-debian-12-r0` images matching the dependency charts because the original tags are
unavailable. They receive no security updates and are for CI only; production defaults remain unchanged.

Fresh installation checks startup and migrations on an empty database. Existing database upgrades, Deno execution
of representative flows, external databases/poolers and migration-role permissions, existing Secrets/PVCs, licensed
audit-log features, AI providers, separate MCP proxy routing and browser ingress/TLS need integration validation.
Preserve existing encryption and JWT Secrets when testing upgrades. Keep application regression tests upstream.

### Glance (`glance`)

Use `make gen CHART=charts/glance`, `make chart-testing CHART=charts/glance` and
`ct install --config config/ct-config.yaml --charts charts/glance` with the standard development cluster.
The five independent fixtures cover defaults, authentication with environment substitutions, native widget layouts,
optional networking resources, included files and assets. The included-file fixture also exercises a non-root
container with a read-only root filesystem. Chart-testing checks installation and readiness; this chart has no
Helm test hooks. Browser login, external widget integrations (including Reddit app authentication), existing
Secrets/ConfigMaps/PVCs, Docker sockets, remote agents and ingress/TLS need separate integration validation.

`make gen` generates the parameter tables and values schema from `values.yaml`. Glance validates widget objects
and included files at startup. Keep the manually maintained widget reference in the chart README for Artifact Hub.

The default image tag comes from `Chart.appVersion`. The root `renovate.json` enables Renovate's
`customManagers:helmChartYamlAppVersions` preset; the `# renovate: image=glanceapp/glance` comment immediately above
`appVersion` opts this chart into Docker tag tracking. Keep `image.tag` empty to retain the fallback. This preset
only updates the annotated version; chart versions, Artifact Hub image annotations and README release notes still
need review in each update. Dependency Dashboard visibility changes only after the configuration reaches the
tracked branch and Renovate runs again.

### Gotenberg (`gotenberg`)

Before we migrate this chart to Gotenberg v9, we must provide and thoroughly verify a **custom argument API** that
works with explicit image versions and custom images. It must let users replace incompatible generated arguments,
with documented precedence and predictable behavior, rather than merely append flags that conflict with defaults.
The current chart generates arguments from the typed `gotenberg` values and has no general argument override;
`extraEnvVars` does not replace command-line arguments. This remains a prerequisite for the future migration,
not a capability provided by the current v8 chart. We must also validate the v9 configuration, monitoring and client
conversion paths and publish migration instructions that preserve a usable route for v8 users.

### Paperless-NGX (`paperless-ngx`)

Run `helm dependency update charts/paperless-ngx` before rendering or linting. The `ci/test-values.yaml` fixture
starts Paperless with PostgreSQL, Redis, Tika and Gotenberg. Empty conversion endpoints let the chart derive
hostnames from chart-testing's release name; these values accept hostnames, not full URLs. The fixture exercises
barcode storage, classifier thresholds, AI parameter/credential mapping, a custom scratch directory, session cleanup,
explicitly empty OIDC MFA trust, ingress and probes. Verify that the empty AMR array parses as an empty list in Django;
an empty environment string selects upstream's default instead. Probes send `Host: localhost`; check that additional
unlisted hostnames are still rejected when `paperless.domain` is set.
AI credentials are placeholders and do not enable a provider.

PostgreSQL and Redis use archived `bitnamilegacy/postgresql:16.4.0-debian-12-r14` and
`bitnamilegacy/redis:7.2.5-debian-12-r0` images only in CI because the original tags are unavailable. These images
receive no security updates; production defaults remain unchanged. Use supported external services or licensed
images for production. The Gotenberg dependency stays on the published `~0.4.0` range; updating it to a later
chart requires that chart to be published and its conversion/filtering behavior validated first.

Fresh installation covers service readiness and initial migrations. Existing database upgrades, representative
document conversion/OCR, real AI providers, OIDC/MFA, external services, existing Secrets/PVCs and browser
ingress/TLS require separate integration validation. Keep application regression tests in the upstream project.

### ntfy (`ntfy`)

Run generation, chart lint and `ct install --config config/ct-config.yaml --charts charts/ntfy` for the fixture.
Check relative and absolute cache/auth/attachment/web-push paths with a custom `ntfy.data.rootPath` for both workload
kinds. A web-push-only database must still mount the data PVC, including when `ntfy.data.pvc.existingClaim` is set.

For persistence checks, grant a disposable topic permission, publish a cached message and upload an attachment.
Replace the pod and verify all three survive; readiness alone will not detect databases written outside the PVC.
When testing upgrades from charts before 0.8.0, use absolute data paths on the PVC or migrate consistent backups
before replacing the old pod, following the consumer upgrade notes. Verify ordinary publishing and supported
templates over TLS, rejection of removed template functions, and the fixture's default-deny topic access.

### Outline (`outline`)

Run `helm dependency update charts/outline` before rendering or linting. The `ci/test-values.yaml` fixture starts
Outline with PostgreSQL and Redis subcharts, local file storage, ingress, probes and a PodDisruptionBudget.
Fixed subchart names match the application's connection settings even when chart-testing chooses a random release
name. PostgreSQL TLS is disabled only in this fixture, and `fsGroup: 1001` permits the container's non-root user to
write local attachments. Non-default Redis unavailability and ephemeral-command timeouts exercise the
environment-variable mappings. The fixture sets the database pool maximum to the minimum supported value of two
and enables the OAuth CIMD fallback to exercise its boolean mapping; actual DCR/MCP flows need an OAuth client.

The fixture pins archived `bitnamilegacy/postgresql:16.4.0-debian-12-r14` and
`bitnamilegacy/redis:7.2.5-debian-12-r0` images matching the dependency charts. They receive no security updates and
are for CI only; production image defaults are unchanged. Use supported external services or licensed images in
production. Do not substitute a different vendor's image into these subcharts without verifying its startup interface.

The OIDC URLs and credentials are placeholders: startup and database migrations can be checked without an identity
provider, but interactive login requires a real provider. Existing database upgrades, external PostgreSQL/Redis,
existing Secrets/PVCs, S3 storage and browser ingress/TLS behavior require separate integration validation.

### LinkStack (`linkstack`)

Use the standard generation, chart lint and `ct install --config config/ct-config.yaml --charts charts/linkstack`
workflow. The fixture exercises native Apache/PHP settings, persistent storage, ingress and all three probes.
It selects `ingress.backendProtocol: https`, matching the chart default. LinkStack generates HTTP asset URLs when
accessed over an HTTP backend, even when Traefik supplies forwarded HTTPS headers. The development file-provider
transport `linkstack-backend@file` skips verification only for this container's self-signed backend certificate;
frontend TLS uses the development CA as usual. Reapply `make cluster-bootstrap` before using this fixture.
During browser validation, check generated asset URLs and redirects for mixed content or redirect loops, including
after initial setup; HTTP pod readiness alone cannot establish proxy behavior.
Readiness checks the initial setup page; it does not establish that account setup or authenticated workflows work.
For persistence validation, retain a test release, modify its `.env`, SQLite database and a custom file, recreate
only its pod, and verify those files are unchanged. Never use a production PVC for this check.

The existing init container seeds only an empty volume and assigns its initial ownership. It must not overwrite
an existing application tree: LinkStack stores application code alongside user data in `/htdocs`, and upgrades of
that tree belong to the upstream Admin Panel updater. The pinned image's `version.json` establishes `appVersion`
for new installations; verify it directly when changing the digest. Real application upgrades, backup restoration,
external databases, custom themes and ingress/TLS need separate integration validation. Keep application update
logic in LinkStack, rather than implementing it in Helm templates or runtime wrappers.

Renovate's scoped regex manager reads the Docker repository, tag and separate digest in this chart's `values.yaml`.
The normal Helm values extractor is disabled only for this dependency because it ignores the separate digest.
Validate config and local extraction/lookup when changing this mapping. Digest updates still need image-version
verification, a chart version bump, Artifact Hub metadata and README updates; the mutable `latest` tag alone cannot
establish the bundled application version. Dashboard visibility follows the next Renovate run on the tracked branch.

### Linkwarden (`linkwarden`)

Run `helm dependency update charts/linkwarden` before rendering or linting, then use the standard generation and
chart-testing workflow. The fixture starts Linkwarden with PostgreSQL, local archive storage, credential login,
ingress and all three probes. The database hostname follows the release name, including chart-testing's random names.

The fixture pins archived `bitnamilegacy/postgresql:16.4.0-debian-12-r14` to match the PostgreSQL dependency chart.
This image receives no security updates and is for CI only; production defaults remain unchanged.

Fresh installation validates startup and migrations on an empty database. Existing database upgrades, populated
link-order backfills, email verification, session/token revocation, SSO, AI tagging, archive capture, external
PostgreSQL, existing Secrets/PVCs and browser ingress/TLS need separate integration validation. In particular,
check upgrade downtime and backup restoration with representative data before a production upgrade to 2.17.0.
Keep application regression tests in the upstream project.

### Lighthouse CI (`lhci`)

The chart uses the existing generation and chart-testing workflow:

```shell
make tools-check
helm dependency update charts/lhci
make gen CHART=charts/lhci
ct lint --config config/ct-config.yaml --charts charts/lhci
ct install --config config/ct-config.yaml --charts charts/lhci
```

The initial chart remains `0.1.0` while it is being developed before its first release; subsequent releases follow
the versioning rules below. Its container release is `1.0.1`, containing upstream LHCI `0.15.1`.

| Fixture                     | Configuration and coverage                                                                                                                                                                                                                                                                                                                                                                                              |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ci/test-values.yaml`       | SQLite Deployment with `Recreate`, custom HTTP/Service ports and SQLite path, migration table and pool options, chart-managed basic auth, PSI configuration, two retention schedules, annotated PVC, ingress/TLS, session affinity, service account, metadata, scheduling, hardened security, an init container and shared scratch volume, extra environment/Secret passthrough, probes and a minimum-availability PDB. |
| `ci/mysql-values.yaml`      | MySQL subchart with custom resource name, database credentials/name and Service port; LHCI Deployment rolling-update strategy, alternate app/Service ports, dialect/pool options, basic auth, writable ephemeral HOME, NodePort with automatic port allocation, an extra Service port, ingress/TLS, resources/probes and a maximum-unavailable PDB.                                                                     |
| `ci/postgresql-values.yaml` | PostgreSQL subchart with custom name/port, auto-generated database TLS certificates, LHCI StatefulSet and governing Service, native CA Secret reference with verification enabled, existing-Secret basic auth using the subchart's service-binding Secret, retention, an existing service account, ingress/TLS, resources/probes and a percentage PDB.                                                                  |

All three fixtures install independently into fresh namespaces. The SQL fixtures pin compatible `bitnamilegacy` images
for CI only because the original `bitnami/*` tags are unavailable. This includes PostgreSQL's `os-shell`
certificate-copy init image when TLS is enabled. These archived images receive no security updates
and are not production recommendations; the chart's default repositories remain `bitnami/*`. The SQL passwords
contain reserved URI characters to exercise the native Sequelize password configuration.

The PostgreSQL fixture reuses its generated service-binding credentials for HTTP basic auth solely to exercise
existing-Secret name/key mapping without an external prerequisite. Production HTTP authentication should use a
separate Secret. The SQLite PSI entry exercises configuration parsing and scheduling, not collection: it uses a
placeholder API key/project and a loopback endpoint that cannot call the real PSI service. Runtime regression tests
belong in the container repository.

For browser testing, bootstrap the development environment described above and install one fixture:

```shell
helm install lhci charts/lhci --namespace lhci-dev --create-namespace -f charts/lhci/ci/test-values.yaml --wait
```

Open `https://lhci.charts.internal` using `ci` / `ci-test-password` and trust the development CA in `secrets/ca.pem`.
The fixture's Service is named `lhci-ci` and exposes port `80`; its application listens on `9101`. The MySQL and
PostgreSQL fixtures use `mysql.lhci.charts.internal` and `postgresql.lhci.charts.internal`; add these to local hostname
resolution if testing them in a browser. They expose HTTP Services on `8080`, targeting app ports `9102` and `9103`.
MySQL basic auth is `mysql-ci` / `ci-http-password`; PostgreSQL uses its fixture database username/password.

All three fixtures reference `lhci-upload-limit@file`, a buffering middleware supplied by the development Traefik
configuration. It preserves the former 10 MiB request-body limit (`10485760` bytes) without adding Traefik custom
resources to the chart or requiring them in a plain chart-testing cluster. Reapply `make cluster-bootstrap` before
browser testing these fixtures. Verify that oversized requests receive HTTP 413 and normal report uploads succeed.

Do not install two Ingress resources for the same host/path; overlapping routes make browser tests ambiguous.
If a development installation already owns a fixture hostname, use another hostname consistently in both
`ingress.hosts` and `ingress.tls`, or remove that development installation before running chart-testing. For example:

```shell
LHCI_CI_INGRESS="--set=ingress.hosts[0].host=lhci-ci.charts.internal"
LHCI_CI_INGRESS+=" --set=ingress.tls[0].hosts[0]=lhci-ci.charts.internal"
ct install --config config/ct-config.yaml --charts charts/lhci --helm-extra-set-args "$LHCI_CI_INGRESS"
```

Remaining manual cases need resources outside these fixtures: an existing SQLite PVC (also test retention/reuse),
external PostgreSQL/MySQL URI Secrets such as CNPG application Secrets, independently managed basic-auth and PSI
Secrets, client TLS certificates, private image-pull Secrets, existing ConfigMap environment passthrough, and
cluster-specific load-balancer, priority-class or dual-stack settings. Provision the prerequisites in the release
namespace, render the corresponding values, install and verify readiness and the intended behavior. Do not add
nonexistent resource names to automated fixtures. Keep `sqlDangerouslyResetDatabase` disabled; destructive reset,
actual PSI collection, application credential parsing and database migration regression coverage belong in the
container project. A ready `/healthz` alone does not prove ongoing SQL connectivity or successful scheduled jobs.

## ✅ How to Contribute

1. Fork this repository, develop, and test your changes
2. Add your GitHub username to the [`AUTHORS`](../.github/AUTHORS) and [`CODEOWNERS`](../.github/CODEOWNERS) files
3. Submit a pull request

_**NOTE**_: In order to make testing and merging of PRs easier, please submit changes to multiple charts in separate
PRs.

### Technical Requirements

- Must follow [Charts best practices](https://helm.sh/docs/topics/chart_best_practices/)
- Must pass CI jobs for linting and installing changed charts with
  the [chart-testing](https://github.com/helm/chart-testing) tool
- Any change to a chart requires a version bump following [SemVer](https://semver.org/) principles.
  See [Immutability](#immutability) and [Versioning](#versioning) below

Once chart changes have been merged and all required tests pass, the release job will automatically run to package
and release changed charts.

### Repository website publication

Edit the landing page, [Pager configuration](../config/pages/pager.yaml) and Artifact Hub metadata under `config/pages/`
on `main`. Chart pages render the existing `charts/<name>/README.md`; generated downloads use the published Helm index.
These READMEs describe current source, which can be ahead of published versions. Download versions come exclusively
from the index. Do not edit generated HTML or merge `main` into `gh-pages`.

Install `pager` from GOpsKit v1.5.0 or newer on PATH, preferably in `~/.local/bin` alongside Carto. Some systems already
provide `/usr/bin/pager` for displaying text: ensure GOpsKit's binary takes precedence. Make does not install it automatically.
The [GOpsKit release assets](https://github.com/adnoctem/gopskit/releases) include Pager tarballs for Linux amd64/arm64
and SHA-256 checksums. The Pages workflow installs a pinned release and verifies its checksum before running it.

Given a separate checkout of `gh-pages` at `dist/published`, run from the repository root:

```shell
make pages-validate
make pages-build
make pages-serve
```

Use `PAGES_SOURCE_DIR=/path/to/gh-pages-checkout` to select another published input and
`PAGES_OUTPUT_DIR=/path/to/output` for build output. The default output is `dist/pages`; rebuilding an existing Pager
output requires `make pages-build PAGES_ARGS=--force`. Additional CLI options can be passed through `PAGES_ARGS`,
for example `make pages-serve PAGES_ARGS="--port 8081"`. Preview watches content, templates and configuration, reloads
the browser after successful rebuilds, and retains the previous valid preview when a change fails validation.

The optional Helm plugin renders a catalog at `charts/` and chart pages such as `linkwarden/`. Its `browse.enabled`
switch controls page generation; `downloads.enabled` independently controls the appended package links. Download
selection, version count and templates are configurable. The Artifact Hub plugin validates metadata and requires the
repository ID to match the previous publication. Neither plugin rewrites the original index or chart sources.

The separate [Pages workflow](../.github/workflows/pages.yaml) builds matching pull requests with read-only access.
Website-source pushes to `main`, successful main releases and manual Pages runs deploy the built artifact. It never
commits or pushes to `gh-pages`, accesses chart signing credentials, or gates chart releases. Deployments serialize and
use current source and published index snapshots. If publication fails, rerun Pages; the previous site stays available.

The repository's **Settings → Pages → Build and deployment → Source** must remain **GitHub Actions**. The `gh-pages`
branch remains Chart Releaser's index store; GitHub serves the uploaded artifact instead of that branch's old landing
files. Chart-release and Pages manual runs have separate purposes.

The canonical site and Helm repository is `https://charts.adnoctem.co/`. In Pages settings, the custom domain is
`charts.adnoctem.co` with **Enforce HTTPS** enabled. DNS routes `charts.adnoctem.co` through a `CNAME` record to
`adnoctem.github.io` (without a repository path). The `_github-pages-challenge-adnoctem.adnoctem.co` TXT record maintains
the organization's Pages verification for the apex domain and its immediate subdomains; retain the record. Pages
verification is separate from DNS routing and the organization's profile verification. See GitHub's
[domain verification guide](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages).

Pager's `site.base-url` and the Helm plugin's `repository-url` both use `https://charts.adnoctem.co/`, with no `/charts/`
project prefix. Chart pages therefore live at paths such as `/linkwarden/`, while `/charts/` is the chart catalog.
Changing the domain requires updating those settings and rebuilding the site; setting the domain in GitHub alone
does not rewrite generated links. `make pages-serve` also previews at `/` with this configuration. The former
`https://adnoctem.github.io/charts/` URL redirects to the custom domain, including chart and index paths.

No `CNAME` file is needed in the publication artifact: custom Actions deployments use the repository's Pages setting
and ignore that file. See GitHub's
[custom-domain guide](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).
After changing the domain, validate and build with Pager, deploy through Pages, and check HTTPS, the catalog and a
chart page, direct package downloads, the old project URL's redirects, and byte-identical index/Artifact Hub metadata.

### Immutability

Chart releases must be immutable. Any change to a chart warrants a chart version bump even if it is only changed to the
documentation.

### Versioning

The chart `version` should follow [SemVer](https://semver.org/).

Each chart is versioned independently. New charts start at `0.1.0`; all chart versions of `0.x.y` remain in
pre-1.0 development. This policy applies to the chart's `version`, not its `appVersion` or container image tag.
The application may be stable while its chart is still undergoing testing.

During pre-1.0 development:

- Breaking changes bump the MINOR chart version, resetting PATCH to zero, for example `0.4.2` → `0.5.0`.
  Values, rendered resources, defaults and application behavior may change incompatibly in these releases.
- Backward-compatible features also bump MINOR. Backward-compatible fixes, documentation changes and application
  updates without breaking deployment changes bump PATCH.
- Every breaking release documents the affected behavior and migration steps in the chart README's `Upgrading`
  section. Commit messages still require a `BREAKING CHANGE:` footer with migration guidance.

Earlier pre-1.0 releases also shipped breaking changes without a major bump. Their published versions remain
immutable; retain their upgrade notes and review them when crossing those releases.

Stable `1.0.0` is an explicit maintainer decision for each chart after sufficient testing and operational validation.
A breaking change alone does not promote a chart to stable, and there is no automatic time-based graduation.
From `1.0.0` onward, breaking changes bump MAJOR, backward-compatible features bump MINOR, and backward-compatible
fixes and documentation changes bump PATCH. Breaking releases continue to require upgrade notes and commit footers.

Pin chart versions for reproducible deployments and review chart release notes, upgrade instructions and relevant
upstream application changes before updating, including during `0.x.y` development.

<!-- Project documentation -->

[architecture]: ARCHITECTURE.md
[conduct]: CODE_OF_CONDUCT.md
[security]: SECURITY.md
[libsh]: https://github.com/adnoctem/libsh
