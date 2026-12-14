# Offline tests

Use `make verify` on Apple silicon macOS with Xcode Command Line Tools and Python 3.9+.
It runs the instrumented checks first, then builds one package in a private temporary
source copy. The normal wire and PDF tests use the extracted release filter and PPD.
The verified package, checksum and synthetic PDFs go to `dist/<version>/`.
Use `make test` for just the normal checks without export or `make test-sanitize`
for the instrumented filter and renderer without packaging. Python uses only its standard library.
No test contacts a printer, opens USB, submits a CUPS job, requires administrator
access, or downloads a dependency.

The suite combines four kinds of checks:

- C unit assertions exercise grayscale conversion, threshold boundaries,
  halftone extremes, and white padding in the renderer's private functions.
- Synthetic CUPS raster contract tests decode the exact output bytes and check
  initialization, bitmap mode, pixel polarity, rows, copies, page ordering,
  options, and rejection of malformed or unsupported input without partial
  printer output.
- Synthetic two-page PDFs for 100 × 150 mm and 4 × 6 inches are converted by macOS CoreGraphics/CUPS to
  verify the real raster formats, page sizing, and collated/uncollated copies.
  The integration check skips if `cupsfilter` is unavailable. Export requires zero skips.
- Package integration checks rebuild in a temporary directory containing a
  generated privacy marker, expand the package without installing it, and check
  its exact file allowlist, modes, root ownership in the BOM, metadata, install
  script identity, ARM64 architecture, ad hoc signature, and release checksum.
  Raw archive names are checked as well as the BOM and expanded filesystem, so
  AppleDouble metadata cannot hide behind the system's resource-fork merging.
  Expanded files and the archive must contain neither the marker nor `/Users/`
  home paths. Shell scripts receive syntax checks. The tests extract the URI and queue decision
  sections and substitute synthetic responses for CUPS commands. They check saved
  and discovered USB devices, conflicting queues, absent printers, job status,
  scheduler failures and exact queue changes without running privileged operations.

The package cleaner is tested for safe path handling, rejection of signed or
unrecognized signature states before mutation, and preservation of every payload
and installer-script byte when cleaning an already-clean unsigned package.

`fixture_writer.c` creates intentionally small, non-personal fixtures through
Apple's CUPS raster writer. The parser in `test_driver.py` uses declared bitmap
lengths, so binary pixel bytes cannot be mistaken for a print command. The
known expected alternating pattern and padding are independent of the driver.
The tests do not contain shipping labels, addresses, printer serial numbers,
private log files, or machine-specific paths.

Sanitizers instrument this project's code and test helpers; Apple's system CUPS
library is not rebuilt or instrumented. LeakSanitizer is disabled because it is
not supported by the macOS sanitizer runtime. Passing tests is evidence for the
covered behavior, not a guarantee that software has no vulnerabilities.
The package itself is always built with release flags.

Physical printing is separate. The maintainer confirmed a diagnostic and a full
page on an SP420 connected to an Apple-silicon Mac running macOS 27.0.1, followed
by a real Pirate Ship label. Automated checks never reproduce those physical
steps or claim to certify barcode readability on every printer.
