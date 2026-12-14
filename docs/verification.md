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

Uncommitted working tree based on `v0.3.0`, Apple silicon, macOS 27.2.1.
The [local installer](../dist/0.3.1/idprt-sp420-macos-native-driver-0.3.1.pkg)
matched its [checksum](../dist/0.3.1/SHA256SUMS.txt) at closeout.
These files are ignored by Git. A fresh build can have a different digest.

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

Next, run the physical checks below with the [100 × 150 mm](../dist/0.3.1/acceptance-100x150mm.pdf)
and [4 × 6 inch](../dist/0.3.1/acceptance-4x6in.pdf) fixtures. Queue checks
used simulated responses. No live install, upgrade, uninstall or print was run.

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

Only the 0.2.0 development build has recorded physical acceptance on macOS
27.0.1 with an Apple silicon Mac and USB SP420, including a real Pirate Ship
label. Automated results establish neither paper quality nor other OS support.
