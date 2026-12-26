Native ARM64 CUPS driver for the USB iDPRT SP420.

This patch keeps malformed print controls from changing saved settings, explains the 1,000-page raster limit and checks pending jobs before installation or removal. Reinstalling refreshes the native queue’s PPD and resets queue options. Record any custom settings first.

A local build of 0.3.1 was installed over 0.2.0 on an Apple-silicon Mac running macOS 27.0.1 and printed a test label and a real shipping label on a USB SP420. Copy ordering is covered by automated tests only. The earlier 0.2.0 development build was tested more fully: a diagnostic, a full-page native-queue test, and a real Pirate Ship label. Other macOS versions and printer models are not claimed as physically tested. The build deployment target is macOS 14.0.

Download the `.pkg` and `SHA256SUMS.txt`, verify the checksum, then open the installer. Select **iDPRT SP420 (Native)** in the normal macOS print dialog. Default stock is 100 x 150 mm; true 4 x 6 inches is a separate choice.

This package is unsigned and not Apple-notarized. The ARM64 executable has an ad hoc signature. The installer was built and tested by GitHub Actions on macOS 26 from the tagged commit. It has no GitHub build-provenance attestation because the release workflow could not get a hosted Mac runner. The macOS 15 check did not run for the same reason. A checksum is provided; it does not replace Apple signing or guarantee vulnerability-free software. Source builds are available for users who prefer to inspect and compile the code. Do not disable Gatekeeper or SIP globally.

Includes reproducible unit/contract/integration/package tests and AddressSanitizer/UndefinedBehaviorSanitizer checks. The MIT license preserves upstream rendering-code attribution. See README, SECURITY, NOTICE, and the changelog for installation, privacy, support boundaries, and uninstalling.
