# Agent guide — Ad Noctem Collective Helm charts

Agent-facing development guide for this repository. [`docs/CONTRIBUTING.md`](CONTRIBUTING.md) is the canonical,
detailed guide (commit format, chart design principles, per-chart dev notes); read it before non-trivial chart work.
This file records what an agent otherwise gets wrong.

## Repository map

- `charts/<name>/` — 16 independent Helm charts (Kubernetes `>=1.26.0`): `Chart.yaml`, `values.yaml`, committed
  `values.schema.json`, `templates/`, `ci/` fixtures and a generated end-user `README.md`.
- `config/` — `ct-config.yaml` (chart-testing), `cr-config.yaml` (chart-releaser), `bitnami-readme-gen.json`,
  `k8s/` (kind cluster, Carto backbone/settings/controller values, kustomize dev setup), `ssl/` (cfssl CA CSR).
- `docs/` — development documentation only (`CONTRIBUTING.md`, `TODO.md`). Never put development notices in a
  chart `README.md`; that file is for end users and is published to Artifact Hub.
- `scripts/hosts.sh` — manages `*.charts.internal` entries in `/etc/hosts`. Requires an installed
  [libsh](https://github.com/adnoctem/libsh) with `LIBSH_DIR` exported, prompts for confirmation, and uses sudo
  when `/etc/hosts` is not writable. Not covered by `make tools-check`.
- `.github/workflows/` — `testing.yaml` (CI), `release.yaml` (release), `superlint.yaml`. `.github/linters/` holds
  the markdownlint, gitleaks, shellcheck, typos and zizmor configs. `.pre-commit-config.yaml` is the full local gate.
- Gitignored: `dist/` (packages), `secrets/` (generated CA), `Chart.lock`, `charts/*/charts/*.tgz`, `.idea/`.

## Makefile lifecycle

The root `Makefile` is the only supported entrypoint. `make help` prints the target list,
`PRINT_HELP=y make <target>` prints that target's usage without executing it, and `DBG_MAKEFILE=1` stops recipe
echoing.

Chart targets take a **repo-relative chart directory**: `CHART=charts/<name>` — the value is passed to Helm
directly and `CHART_NAME` is derived with `basename`, so a bare chart name fails. `VALUES` is a chart-local
relative path (`ci/test-values.yaml`), applied as `$(CHART)/$(VALUES)`. `RELEASE_NAME` defaults to
`<chart>-test`.

| Stage          | Command                                                                  |
| -------------- | ------------------------------------------------------------------------ |
| Prerequisites  | `make tools-check` (then install whatever it reports missing)            |
| Local CA       | `make secrets` — cfssl CA into `secrets/`; required before `make env`    |
| Dev cluster    | `make env` — kind + Carto (Traefik, cert-manager) + kustomize + hosts    |
| Render         | `make template CHART=charts/<name> [VALUES=ci/test-values.yaml]`         |
| Dry run        | `make dry-install CHART=charts/<name> [VALUES=...]`                      |
| Deploy         | `make install` / `make upgrade CHART=charts/<name> [VALUES=...]`         |
| Codegen        | `make gen CHART=charts/<name>`                                           |
| Full rebuild   | `make all` — `gen` + `prettier --write` + `build` for every chart        |
| Package        | `make build CHART=charts/<name>` → `dist/<name>-<version>.tgz`           |
| Lint           | `make lint` — markdownlint, actionlint, shellcheck, shfmt, chart-testing |
| Chart lint     | `make chart-testing [CHART=charts/<name>]` — `ct lint --all` when unset  |
| Secret scan    | `make gitleaks` — **not** part of `make lint`                            |
| Registry login | `make registry-login REGISTRY_USER=<user>` — uses `gh auth token`        |
| Teardown       | `make prune` — deletes the kind cluster and removes hosts entries        |

Notes:

- `install`/`upgrade`/`template` do not pass `--namespace`; the release lands in the active kubeconfig namespace.
- `make gen` and `make all` need network access: `gen` runs `npx @bitnami/readme-generator-for-helm`, and `all`
  calls `prettier --write` directly, so `prettier` must be on `PATH` (pre-commit uses `bun x prettier` instead).
- `tools-check` only verifies `helm carto pager kind npx cfssl cfssljson kubectl yq` (Mike Farah's yq v4). `make lint` additionally needs
  `ct`, `markdownlint`, `actionlint`, `shellcheck` and `shfmt`. Pre-commit manages its own hook environments and
  only needs `pre-commit` and `bun` on `PATH` (for the local Prettier hook). `yq` is invoked whenever `CHART` is
  set, even though the computed `CHART_VERSION` is currently unused.
- `ct install` has no Make target. Run `ct install --config config/ct-config.yaml [--charts charts/<name>]` against
  a kind cluster (CI does this). It installs every `ci/*-values.yaml` fixture separately.
- The kind cluster is named `<checkout-directory-basename>-charts` (`PROJ_NAME` derives from `ROOT_DIR_NAME`, not
  the git repo name). The kind config binds host ports 80/443 and API server `0.0.0.0:6443`.
- Development hostnames are `*.charts.internal`; a chart whose fixture uses Ingress needs its hostname added to
  `scripts/hosts.sh` to be resolvable locally. Use the `traefik` ingress class. Avoid overlapping
  host/path routes — remove the conflicting install or use another hostname.
- `make cluster-bootstrap` targets `kind-<checkout-directory-basename>-charts`. Carto manages the explicit namespaces
  in `config/k8s/backbone.yaml` and applies cert-manager then Traefik, waiting for readiness and Jobs. Before Traefik,
  Make uses `yq` to read that same repository/version pin and server-side applies its CRDs with conflict takeover;
  Helm does not update CRDs, and their changes are outside atomic rollback. Make applies
  the local CA and issuer once and waits for the issuer to be ready. Only `make env` adds hosts entries. Recreate old
  ingress-nginx environments with `make prune` then `make env`; cluster-local data is deleted, but the CA is retained.
- Make runs Carto from the repository root with explicit `--config`, `--backbone` and `--charts-dir` paths derived
  from `CONFIG_K8S_DIR`; controller values live under `config/k8s/charts`.
  `carto render` returns merged values, not manifests. Use GOpsKit v1.4.1 or newer for namespace management, apply
  wait/timeout settings and settings-relative paths. Tools are externally installed; Make only reports missing executables.
- `make secrets` writes a `kustomization.yaml` that `make env` applies via `config/k8s/kustomize`, provisioning the
  `root-ca` Secret consumed by the `development-issuer` ClusterIssuer.

## Code generation

- `make gen CHART=...` regenerates both `values.schema.json` and the `## Parameters` tables in the chart
  `README.md` from the `## @param` / `## @section` comments in `values.yaml`
  (config: `config/bitnami-readme-gen.json`).
- Never hand-edit `values.schema.json` or the generated parameter tables. Change the `values.yaml` comments and
  re-run `make gen`. Re-run after every `values.yaml` change; use `make all` for changes spanning many charts.
- Every chart change (including README-only) requires a `Chart.yaml` `version` bump — chart releases are immutable.
  New charts start at `0.1.0`. During `0.x.y` development, breaking changes bump MINOR and reset PATCH; from `1.0.0`
  onward they bump MAJOR. Always document breaking changes and migration steps in the chart README's `Upgrading`
  section and a `BREAKING CHANGE:` commit footer. Stable `1.0.0` requires an explicit maintainer decision after
  testing and operational validation; never promote a chart to stable solely because a change is breaking.
- Charts with subchart dependencies (e.g. `lhci`) commit neither lockfile nor vendored packages: run
  `helm dependency update charts/<name>` after cloning and before rendering or linting.

## Chart conventions that differ from Helm defaults

Full rules: [Chart Design Principles](CONTRIBUTING.md#-chart-design-principles). The most commonly missed:

- One Kubernetes resource per `templates/*.yaml`, named after the kind in camelCase (`deployment.yaml`,
  `svc.yaml`). If a chart renders multiple resources of the same kind, combine them into one pluralized file
  (`secrets.yaml`) with `---` separators. Shared logic goes in `_`-prefixed partials (`_helpers.tpl`,
  `_podSpec.tpl`) so Helm does not render them as manifests.
- `ci/test-values.yaml` is an expansive, runnable development configuration, not a minimal smoke test. Extra
  fixtures (`ci/mysql-values.yaml`, ...) must install independently, with no production credentials, paid
  services, or operator-managed resources.
- Model configuration as dedicated, typed `values.yaml` fields with `## @param` docs instead of an
  `extraEnvVars`-style passthrough; only document deliberate exceptions.
- Optional Bitnami dependencies use `oci://registry-1.docker.io/bitnamicharts`; that is separate from the Helm
  dependency repos `https://charts.bitnami.com/bitnami` and `https://apache.jfrog.io/artifactory/tika` used by
  chart-testing and release.
- Keep application logic in the container: no runtime shell/JS wrappers in charts and no Helm test pods. Prefer
  external/operator-managed databases (e.g. CloudNativePG) for production; subcharts are convenience.
- New chart: mirror a neighboring chart's structure and style, add it to the root `README.md` overview table,
  add its ingress hostname to `scripts/hosts.sh` if the fixture uses one, and add the author to
  `.github/AUTHORS` and `.github/CODEOWNERS`.
- Chart or app version bumps also update the root `README.md` overview table in the same commit; it is
  maintained by hand.

## Commit and PR conventions

- Conventional Commits: `type(scope): summary` with types `build|ci|docs|feat|fix|perf|refactor|test|chore` and
  scopes `charts|charts/<name>|k8s|make|scripts|config`. Imperative present tense, lowercase, no trailing period.
- The body is mandatory for everything except `docs` commits, must be at least 20 characters, and explains why.
  Breaking changes use a `BREAKING CHANGE:` footer with migration steps.
- PR titles must start with a valid scope (e.g. `fix(charts/linkwarden): ...`); changes to multiple charts go in
  separate PRs; push new commits instead of force-pushing during review. The checklist requires the chart version
  bump and an `.github/AUTHORS` entry for new contributors.

## CI and release

- `.github/workflows/development.yaml` runs on development infrastructure changes. It installs a checksum-verified
  Carto release, creates kind and a disposable CA, then runs `make cluster-bootstrap` twice without hosts-file edits.
- `.github/workflows/testing.yaml` runs on `charts/**` changes. Pre-commit and change detection start independently;
  `ct lint`, Artifact Hub `ah lint` (inside `charts/`) and `ct install` on kind run after change detection, without
  gating installation on lint results. Automatic release dispatch on a push to `main` requires every job to succeed.
- `.github/workflows/release.yaml` releases charts via that dispatch or a manual run: chart-releaser publishes signed
  GitHub releases and the Helm index, then pushes packages to GHCR. Website jobs do not gate chart releases.
- `.github/workflows/pages.yaml` independently builds the website with GOpsKit's Pager and deploys a Pages artifact.
  Matching PRs build without deployment privileges; source pushes to `main`, successful main releases and manual runs
  publish. GitHub Pages must use the GitHub Actions source. Chart-releaser remains the only automated index writer.
- Website configuration lives in `config/pages/pager.yaml` on `main`. `make pages-build` reads `dist/published` (a
  separate `gh-pages` checkout), preserves index bytes and Artifact Hub identity, and writes `dist/pages`. Override
  these paths with `PAGES_SOURCE_DIR` and `PAGES_OUTPUT_DIR`. Use `PAGES_ARGS=--force` to rebuild existing Pager output.
  `make pages-validate` checks without output writes; `make pages-serve` provides live preview. Use GOpsKit v1.5.0 or newer,
  with its `pager` preceding the system text pager on PATH. Never merge `main` into `gh-pages` or edit chart sources there.
- `.github/workflows/superlint.yaml` runs Super-Linter with several validators intentionally disabled — YAML
  validation is off because Helm templates are not valid YAML, and JSON/YAML Prettier is off for the same reason.
- Renovate (`.github/renovate.json`) bumps dependencies, GitHub Actions (pinned to digests) and pre-commit hooks;
  expect `chore(deps): ...` commits from it.

## Local verification order

1. `pre-commit run --all-files` — closest match to CI's quality job; catches markdownlint, actionlint, zizmor,
   typos, gitleaks, shellcheck, shfmt and Prettier issues that `make lint` does not.
2. `make gen CHART=charts/<name>` after any `values.yaml`/README/schema edit, then `make lint`.
3. `make chart-testing CHART=charts/<name>` for a focused chart lint.
4. For install verification: `make secrets`, `make env`, then
   `ct install --config config/ct-config.yaml --charts charts/<name>` or
   `make install CHART=charts/<name> VALUES=ci/test-values.yaml`.
5. `make prune` when finished with the dev cluster.
