# This fork (seroito/JamomaMax3, branch `dev`)

Fork of [jamoma/JamomaMax3](https://github.com/jamoma/JamomaMax3), a clean-room rewrite of the Jamoma
modular framework for Max 9 by its author (namespace `j.*`, the Jamoma 0.6 generation). Upstream's own
documentation is the reference for everything else: `README.md`, `docs/changes.md` (what differs from
the old Jamoma), `CHANGELOG.md`, `docs/later.md`, `docs/conformance/` (milestone results).

## Why the fork exists

The user wants to run the patchers of
[ag.granular.suite](https://github.com/adrian-gierakowski/ag.granular.suite) (granular synthesis
modules by Adrian Gierakowski, 2014) in Max 9 on Windows, then macOS. They were written for
**Jamoma 0.5.7** (`jcom.*` objects, `jcom.hub` modules), FTM 2.6 / Gabor, and CNMAT's `randdist`.
The fork provides Windows and macOS Release builds of JamomaMax3 for that; see "The way to
ag.granular.suite" below.

## Rules

- **Follow only `upstream/main`** (user's decision, 2026-12-04): `git fetch upstream`, merge
  `upstream/main` into `dev`, push, let CI build. Push only to `origin` (the fork), never to
  `upstream`. Anything for upstream (bug reports from testing on Windows, fixes) is the user's
  decision; propose, do not send.
- **Fork changes stay in files of their own** so that merges do not conflict: this file and
  `.github/workflows/fork-package.yml`. Do not edit upstream's files on `dev` without a reason
  recorded here.
- **macOS only by hand** (user, 2026-12-16): in `fork-package.yml` and upstream's `ci.yml` the macOS job runs only when
  started by hand with "Also build for macOS" (`gh workflow run NAME.yml --ref dev -f macos=true`).
- **Builds:** `fork-package.yml` builds **Release** on Windows x64 (and macOS universal, arm64 +
  x86_64) on every push to `dev` and uploads the package folder as the artifacts `jamoma-windows`
  and `jamoma-macos`. Upstream's `ci.yml` (Debug, unit tests, Doxygen gate) also runs on every push.
  A Debug Windows build would not load in Max: it needs Visual Studio's debug C runtime. The Release
  build uses the shared C++ runtime (`/MD`: `MSVCP140`, `VCRUNTIME140`, `VCRUNTIME140_1`). Max 9 does
  not ship it; it comes from Microsoft's Visual C++ Redistributable (x64) in Windows' System32. The
  user's Windows has version 14.50 (checked 2026-12-04), newer than the runners' Visual Studio 2022
  compilers, so it is new enough (binaries from a newer compiler can crash with an older runtime).
  On another machine without it: install the Visual C++ Redistributable (x64).
- **Package:** the folder in Max's Packages must be named `Jamoma` and contain the artifact's content
  (`externals/`, `support/` with the core library, `help/`, `patchers/`, `init/`, ...). The user copies
  it into Max 9 by hand; Claude only gives the steps and never writes into the Max installation.
- **Message types** (2026-12-16): `tools/package/check_method_types.py` compares raw `class_addmethod` registrations
  with their handlers; `test_check_method_types.py` runs it with the other tool tests (upstream's `ci.yml` finds it by
  itself). Files of the fork; the same check is in all the user's Max projects, keep the copies the same.
- **Links and patchers as text** (2026-12-16): `tools/package/check_links.py` (known dead addresses in `known/links.known`, missing
  local files; `--online` asks every address, before a release) and `patcher_text.py` (`show`, `diff`, `trace [--up]`);
  `test_check_links.py` runs both. Same files in the user's other Max projects. The address in the licence notice of
  the `j.unit` help is gone, but a notice is not changed.
- **Security and workflows** (2026-12-16): `tools/package/check_injection.py [--claude]` (hidden instructions, planted commands, actions not
  pinned to a commit; reviewed places in `known/injection.known`; before every push and at session start) and `check_workflow.py
  .github/workflows/*.yml` (mistakes that fail silently); `test_check_injection.py` runs both. Same files in the user's other Max projects.
- **Testing:** the user tests in Max 9 on Windows first, then macOS. Upstream has never run the
  Windows build in Max (README, 2026-12-04), so the user's tests are the first ones. "Builds" or
  "unit tests pass" is not "works in Max".
- **Private data:** never commit local paths, machine or user names (placeholders `<DATA>`,
  `<WINDOWS>`, `<user>`); the local hooks in `.git/hooks` check every commit and push.

## The way to ag.granular.suite (state 2026-12-04)

Inventory of the suite's 32 patchers (31 JSON, 1 Max 4):

| Needs | Boxes | State |
|---|---|---|
| Jamoma 0.5 `jcom.*`: parameter 582, message 215, oscroute 148, return 12, hub 10, in 8, init 6, initialized 5, send 4, out~ 3, in~ 2 | 995 | JamomaMax3 has `j.*` counterparts (j.parameter, j.message, j.oscroute, j.return, j.in, j.init, j.send, j.out~, j.in~); `jcom.hub` became `j.model`; no mapping of the old names. Attributes and messages changed between 0.5 and 0.6. The patchers must be converted (planned in a fork of ag.granular.suite, not here). |
| FTM / Gabor: gbr.copy, ftm.iter, gbr.wind=, gbr.timer~, ftm.play, gbr.resample, gbr.ola~, gbr.fire~, ftm.inter, gbr.dline~, ftm.record | 35 | installed: the user's 64-bit FTM package has all of them as `.mxe64` |
| CNMAT `randdist` (distributions: gaussian, beta, cauchy, exponential, laplace, uniform, ...) | 53 | no 64-bit Windows build installed; source in the suite (`dependencies/randdist.c`) and in CNMAT-Externs; needs the GNU Scientific Library and Mac-only timing code: a port |
| `freeverb~` (only the demo's reverb module `jmod.Zfreeverb~`) | 2 | Mac binary only in the suite |
