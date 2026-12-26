# Release verification

Use a new patch version for changed behavior. Never move a published tag.
Update `VERSION`, the changelog and [release notes](release-notes.md) together.
The build derives the filter diagnostic, package metadata, filename and installed
PPD nickname from `VERSION`. The source PPD stays usable without a version suffix.

## Automated evidence

Run `make verify` once. It exercises ASan/UBSan builds, then checks the release
filter and PPD extracted from a single private build. [Offline tests](../tests/README.md)
cover rendering, both stock sizes, copy ordering, malformed jobs, simulated queue
operations, package ownership and contents, signature, checksum and privacy.
A successful run retains the tested bytes under `dist/<version>/`. Check the
printed SHA-256 against the package you use. Do not infer identity from a filename.

The tag workflow requires a matching version. It records the checked-out commit,
runner OS, checks and checksum in the draft notes, attests the tested installer
and checks the downloaded artifact again before creating the draft. Verify the
draft asset against the build checksum and GitHub attestation before publication.
The installer is unsigned and not Apple-notarized. Keep release records free of
local paths, printer identifiers, logs and real shipping documents.

## Local 0.3.1 candidate · December 13, 2026

Working tree based on `v0.3.0`, uncommitted at the time, Apple silicon, macOS 27.2.1.
The local installer matched its checksum at closeout. Installers and fixtures
under `dist/` are ignored by Git, so a fresh clone does not include them.
Run `make verify` to create them. A fresh build can have a different digest.

```text
a54932d13eee42387e4db1e5a6c2c19495e53b21193a03281b3fc51fc59b057c
```

- [Verification](../Makefile) passed 34 normal and 20 sanitizer tests. Clang
  analysis reported no findings. A mismatched PPD blocked export.
- The [packaged filter](../src/rastertosp420.c) produced byte-identical output
  to the pre-change working build for both stock sizes and collation modes.
  Malformed settings preserved printer state in the command stream. The
  1,001-page fixture emitted no printer commands.
- Retaining the tested installer avoids rebuilding after inspection. Three local
  runs per workflow measured a median of 5.32 s for one build versus 6.40 s
  for three. The [release workflow](../.github/workflows/release.yml) was
  checked locally only. GitHub execution and provenance remain unverified.

Queue checks used simulated responses. No live install, upgrade, uninstall or
print was run.

### Rebuild · December 23, 2026

Built from `c4c37bc` plus uncommitted attribution and documentation edits, on
Apple silicon, macOS 27.0.1. `make verify` passed.
This local installer replaces the December 13 build as the candidate for
physical testing:

```text
253698a63479347c66b6846507bb402f488dda3d62d11683c3b0e2aacfd995c8
```

Physical result, same day, on macOS 27.0.1 with a USB SP420:

- Upgraded over the 0.2.0 development build. The installed files matched the
  package contents byte for byte and the native model showed 0.3.1.
- The native queue remained the system default, the vendor queue remained
  present and options were at their defaults.
- Two jobs completed on the native queue. The maintainer reported a good test
  label and a good real shipping label. The stock size was not recorded.
- Not recorded: the second stock size, collated and uncollated copies, a
  disconnected install and uninstall.

A later local build changed the package and signing identifiers and the
uninstaller's receipt cleanup. `make verify` passed. With signatures removed, its
filter is byte-identical to the printed build, and its PPD is unchanged. It
installed over the printed build and the installed files matched the package. No
print from this build is recorded:

```text
726971f0f1c484bb909bcd07c8ec8d846f458fc1cc8cd9e45b165577c8c13c74
```

### GitHub-built release package · December 26, 2026

The release workflow was cancelled three times because no hosted Mac runner was
available. The 0.3.1 package therefore comes from the
[CI run](https://github.com/krn65/idprt-sp420-macos-native-driver/actions/runs/51367200971)
for commit `46d3688`, the commit tagged `v0.3.1`. It has no build-provenance
attestation. `make verify` and static analysis passed in that macOS 26 job. The
macOS 15 job never started.

```text
38bcca0e7b59170822ffda88543f525d2afc3e639a57899dba87e2b3e8efb2fa
```

- The download matched the digest GitHub recorded for the CI artifact. The
  license, PPD, uninstaller and installer scripts matched the tag or the
  December 23 local build.
- The compiled filter differs because the compiler and SDK differ. Both filters
  gave identical exit codes and printer bytes for 568 synthetic jobs, including
  both stock sizes and collation modes.
- This package has not been installed or printed from.

## Physical acceptance

Use an authorized test Mac and USB SP420. Record the candidate SHA-256, macOS
version, stock, result and any skipped cases in the draft notes. Update the
physical status only for the exact artifact tested. Keep the previous installer
and record custom queue options for rollback. Do not interrupt active jobs.

1. Check connected installation and disconnected installation separately. The
   connected printer should get a dedicated unshared native queue. Without a
   saved URI or connected printer, verify manual setup using the installed PPD.
2. Upgrade with an existing vendor queue. Check that the default and vendor
   queues remain unchanged, the native model shows the new version and its
   options reset. Restore desired options explicitly.
3. Open the matching `acceptance-*.pdf` from `make verify` in Preview. Select
   the matching stock at 100%. Check the complete border, a 25.4 mm square
   measured between stroke centers, readable text and one clean feed per page.
   Scan the Code 39 symbol for `SP420`. With two copies expect 1, 2, 1, 2
   collated and 1, 1, 2, 2 uncollated. Record each stock actually tested.
4. With the native queue idle, check uninstall removes only the dedicated queue
   and driver files. Restore the previous package and options if needed.

The 0.2.0 development build has the fullest recorded physical acceptance, on
macOS 27.0.1 with an Apple silicon Mac and USB SP420, including a real Pirate
Ship label. The local 0.3.1 build has the limited result recorded above. Automated results establish neither paper quality nor other OS support.
