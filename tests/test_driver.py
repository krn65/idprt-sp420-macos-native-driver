#!/usr/bin/env python3
"""Offline tests. No printer, network, root access, or Python packages required."""
from __future__ import annotations

import hashlib
import os
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SANITIZE = "--sanitize" in sys.argv
if SANITIZE:
    sys.argv.remove("--sanitize")


def command(args, **kwargs):
    return subprocess.run(args, capture_output=True, timeout=30, **kwargs)


def decode_job(data):
    """Parse output by declared bitmap lengths, never by scanning binary pixels."""
    if not data.startswith(bytes(512) + b"\r\n"):
        raise AssertionError("missing vendor initialization preamble")
    pos = 514
    pages = []
    while pos < len(data):
        start = pos
        match = re.search(rb"BITMAP 0,0,(\d+),(\d+),1,", data[pos:])
        if not match:
            raise AssertionError("missing mode-1 bitmap")
        pos += match.end()
        width, height = map(int, match.groups())
        payload = data[pos:pos + width * height]
        if len(payload) != width * height:
            raise AssertionError("short bitmap")
        pos += len(payload)
        tail = re.match(rb"\r\nPRINT 1,(\d+)\r\n", data[pos:])
        if not tail:
            raise AssertionError("missing page print command")
        pos += tail.end()
        pages.append({"width_bytes": width, "height": height,
                      "pixels": payload, "copies": int(tail[1]),
                      "commands": data[start:start + match.start()]})
    return pages


STOCK = {"w283h425": ("100x150mm", 283.4646, 425.1969, b"SIZE 100.0 mm, 150.0 mm\r\n"),
         "w288h432": ("4x6in", 288, 432, b"SIZE 101.6 mm, 152.4 mm\r\n")}


def pdf_fixture(size, pages=2):
    """Create a tiny synthetic PDF using only the standard library."""
    stock, width, height, _ = STOCK[size]
    # Fixed Code 39 *SP420*, nine alternating elements per character.
    bars = []
    x = (width - 111 * 1.5) / 2
    for pattern in (0x094, 0x046, 0x052, 0x031, 0x061, 0x034, 0x094):
        for bit in range(8, -1, -1):
            length = 4.5 if pattern & (1 << bit) else 1.5
            if bit % 2 == 0:
                bars.append(f"{x:.3f} 80 {length} 48 re f")
            x += length
        x += 1.5
    objects = [b"", b""]
    kids = []
    for page in range(pages):
        page_id = len(objects) + 1
        content_id = page_id + 1
        font_id = 3 + pages * 2
        kids.append(f"{page_id} 0 R")
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] "
                        f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                        f"/Contents {content_id} 0 R >>").encode())
        stream = (f"1 w 12 12 {width-24} {height-24} re S 40 200 72 72 re S\n"
                  f"BT /F1 18 Tf 30 370 Td (SP420   /   PAGE {page + 1}) Tj ET\n"
                  f"BT /F1 12 Tf 30 345 Td ({stock}    Print at 100%) Tj ET\n"
                  "BT /F1 12 Tf 130 235 Td (1 inch square) Tj ET\n"
                  "BT /F1 12 Tf 120 60 Td (SP420) Tj ET\n"
                  + "\n".join(bars) + "\n").encode()
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {pages} >>".encode()
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend((f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
                 f"startxref\n{xref}\n%%EOF\n").encode())
    return bytes(data)


class ReleaseBuild:
    """One private build shared by the wire tests and package inspections."""

    def __init__(self, work):
        self.work = work
        # A generated marker catches build-directory leaks without encoding a
        # maintainer's account name or other personal information in this suite.
        self.source = self.work / ("PRIVATE_SOURCE_MARKER_" + os.urandom(8).hex())
        self.source.mkdir()
        for name in ["src", "ppd", "scripts"]:
            shutil.copytree(ROOT / name, self.source / name)
        for name in ["LICENSE", "VERSION"]:
            shutil.copy2(ROOT / name, self.source / name)
        self.version = (self.source / "VERSION").read_text(encoding="utf-8").strip()
        result = command(["/bin/sh", "scripts/build-package.sh"], cwd=self.source)
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace"))
        self.package = self.source / "dist" / f"idprt-sp420-macos-native-driver-{self.version}.pkg"
        self.expanded = self.work / "expanded"
        result = command(["/usr/sbin/pkgutil", "--expand-full", str(self.package),
                          str(self.expanded)])
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace"))

    def export(self):
        dest = ROOT / "dist" / self.version
        dest.mkdir(parents=True, exist_ok=True)
        for path in (self.package, self.package.parent / "SHA256SUMS.txt"):
            shutil.copyfile(path, dest / path.name)
        digest = hashlib.sha256((dest / self.package.name).read_bytes()).hexdigest()
        checksum = (dest / "SHA256SUMS.txt").read_text(encoding="utf-8")
        if checksum != f"{digest}  {self.package.name}\n":
            raise RuntimeError("Exported package checksum mismatch")
        for size, (stock, *_) in STOCK.items():
            (dest / f"acceptance-{stock}.pdf").write_bytes(pdf_fixture(size))
        print(f"Verified {dest / self.package.name}  SHA256 {digest}")


release = None


def setUpModule():
    global release
    if not SANITIZE and release is None:  # Also support unittest discovery.
        workspace = tempfile.TemporaryDirectory(prefix="sp420-package-tests-")
        unittest.addModuleCleanup(workspace.cleanup)
        release = ReleaseBuild(Path(workspace.name))


def tearDownModule():
    """Python 3.9 runs registered module cleanups only when this hook exists."""


class NativeDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = tempfile.TemporaryDirectory(prefix="sp420-tests-")
        cls.work = Path(cls.workspace.name)
        cls.env = os.environ.copy()
        cls.env["PPD"] = str(ROOT / "ppd/idprt-sp420-native.ppd")
        cls.env["TMPDIR"] = str(cls.work)
        cls.env["ASAN_OPTIONS"] = "detect_leaks=0:abort_on_error=1"
        cls.env["UBSAN_OPTIONS"] = "halt_on_error=1:print_stacktrace=1"
        cls.binary = cls.work / "rastertosp420"
        cls.fixture = cls.work / "fixture-writer"
        cls.units = cls.work / "test-render"
        flags = ["-Wall", "-Wextra", "-Werror", "-Wno-deprecated-declarations"]
        flags += (["-O1", "-g", "-fno-omit-frame-pointer", "-fsanitize=address,undefined"]
                  if SANITIZE else ["-O2"])
        targets = [(ROOT / "tests/fixture_writer.c", cls.fixture),
                   (ROOT / "tests/test_render.c", cls.units)]
        if SANITIZE:
            targets.append((ROOT / "src/rastertosp420.c", cls.binary))
        else:
            driver = release.expanded / "Payload/Library/Printers/SP420Native"
            cls.binary = driver / "rastertosp420"
            cls.env["PPD"] = str(driver / "idprt-sp420-native.ppd")
        for source, target in targets:
            result = command(["xcrun", "clang", *flags, str(source), "-lcups", "-o", str(target)])
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace"))

    @classmethod
    def tearDownClass(cls):
        cls.workspace.cleanup()

    def fixture_data(self, mode="W8"):
        path = self.work / "fixture.ras"
        result = command([str(self.fixture), mode, str(path)], env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return path.read_bytes()

    def run_filter(self, data, options="", copies="1", extra_env=None):
        env = self.env.copy()
        if extra_env:
            env.update(extra_env)
        result = command([str(self.binary), "1", "synthetic-user", "synthetic-title",
                          copies, options], input=data, env=env)
        self.assertNotIn(b"AddressSanitizer", result.stderr)
        self.assertNotIn(b"runtime error:", result.stderr)
        return result

    def valid(self, mode="W8", **kwargs):
        result = self.run_filter(self.fixture_data(mode), **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return decode_job(result.stdout)

    def rejected(self, data, **kwargs):
        result = self.run_filter(data, **kwargs)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"", "failed jobs must not emit printer commands")
        return result

    def test_private_renderer_units(self):
        result = command([str(self.units)], env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertIn(b"unit assertions passed", result.stdout)

    def test_exact_golden_bitmap_and_padding(self):
        pages = self.valid()
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0]["pixels"], b"\xaa\xaf\x55\x57")
        self.assertEqual((pages[0]["width_bytes"], pages[0]["height"]), (2, 2))

    def test_supported_color_spaces_are_equivalent(self):
        golden = self.valid()[0]["pixels"]
        for mode in ["K8", "W1bit", "K1bit", "rgb"]:
            with self.subTest(mode=mode):
                self.assertEqual(self.valid(mode)[0]["pixels"], golden)

    def test_vendor_default_commands(self):
        page = self.valid()[0]
        self.assertEqual(page["commands"], b"SIZE 101.6 mm, 152.4 mm\r\n"
                         b"SET TEAR ON\r\nSET CUTTER OFF\r\nSET PEEL OFF\r\nCLS\r\n")
        self.assertEqual(page["copies"], 1)

    def test_metadata_is_not_in_wire_output(self):
        result = self.run_filter(self.fixture_data())
        if not SANITIZE:
            self.assertIn(f"DEBUG: rastertotspl {release.version}:".encode(), result.stderr)
        self.assertNotIn(b"synthetic-user", result.stdout)
        self.assertNotIn(b"synthetic-title", result.stdout)

    def test_header_copies_are_not_multiplied(self):
        self.assertEqual(self.valid("copies", copies="3")[0]["copies"], 3)

    def test_zero_header_copies_uses_argument(self):
        self.assertEqual(self.valid("copies-zero", copies="2")[0]["copies"], 2)

    def test_multiple_pages_preserve_order(self):
        pages = self.valid("multipage")
        self.assertEqual(len(pages), 2)
        self.assertEqual(pages[0]["pixels"], b"\xaa\xaf\x55\x57")
        self.assertEqual(pages[1]["pixels"], b"\x55\x57\xaa\xaf")

    def test_software_rotation(self):
        self.assertEqual(self.valid(options="Rotate=180")[0]["pixels"], b"\x55\x57\xaa\xaf")

    def test_explicit_supported_controls(self):
        page = self.valid(options="Darkness=9 PrintSpeed=3 MediaTracking=Gap GapHeight=3")[0]
        self.assertIn(b"DENSITY 9\r\n", page["commands"])
        self.assertIn(b"SPEED 3\r\n", page["commands"])
        self.assertIn(b"GAP 3 mm, 0 mm\r\n", page["commands"])

    def test_invalid_printer_settings_keep_printer_state(self):
        # Malformed controls must not change persistent printer settings.
        default = self.valid()[0]["commands"]
        for options in ["MediaTracking=Black-Mark", "MediaTracking=gapp", "Darkness=abc",
                        "MediaTracking=Gap GapHeight=bad", "MediaTracking=BlackMark GapHeight=2mm",
                        "Darkness=9mm", "PrintSpeed=fast", "PrintSpeed="]:
            with self.subTest(options=options):
                self.assertEqual(self.valid(options=options)[0]["commands"], default)
        # Recognized choices and numeric clamping keep their existing behavior.
        for options, expected in [("MediaTracking=BlackMark", b"BLINE 2 mm, 0 mm\r\n"),
                                  ("MediaTracking=continuous", b"GAP 0 mm, 0 mm\r\n"),
                                  ("Darkness=20", b"DENSITY 15\r\n"),
                                  ("PrintSpeed=0", b"SPEED 1\r\n")]:
            with self.subTest(options=options):
                self.assertIn(expected, self.valid(options=options)[0]["commands"])

    def test_halftone_modes_keep_binary_extremes(self):
        golden = self.valid()[0]["pixels"]
        for mode in ["Ordered", "Diffusion"]:
            with self.subTest(mode=mode):
                self.assertEqual(self.valid(options="Halftone=" + mode)[0]["pixels"], golden)

    def test_reject_bad_raster_formats_and_bounds(self):
        for mode in ["bad-format", "wide", "tall", "bad-resolution", "bad-order",
                     "large-media", "copies-excess"]:
            with self.subTest(mode=mode):
                self.rejected(self.fixture_data(mode))
        with self.subTest(mode="too-many-pages"):
            result = self.rejected(self.fixture_data("too-many-pages"))
            self.assertIn(b"ERROR: Jobs are limited to 1000 raster pages", result.stderr)

    def test_reject_truncated_pixel_stream(self):
        self.rejected(self.fixture_data("truncated-pixels"))

    def test_reject_partial_second_header(self):
        self.rejected(self.fixture_data() + b"incomplete second raster header")

    def test_reject_empty_and_invalid_stream(self):
        for data in [b"", b"not a raster stream", b"RaS2"]:
            with self.subTest(length=len(data)):
                self.rejected(data)

    def test_reject_truncations_without_partial_output(self):
        data = self.fixture_data()
        for end in [1, 3, 8, 100, len(data) - 13, len(data) - 1]:
            with self.subTest(end=end):
                self.rejected(data[:end])

    def test_reject_invalid_copy_argument(self):
        for copies in ["0", "-1", "1000", "abc", "1\nPRINT 1,9", "9" * 80]:
            with self.subTest(copies=copies):
                self.rejected(self.fixture_data(), copies=copies)

    def test_missing_ppd_uses_safe_defaults(self):
        pages = self.valid(extra_env={"PPD": str(self.work / "absent.ppd")})
        self.assertEqual(pages[0]["pixels"], b"\xaa\xaf\x55\x57")

    @unittest.skipUnless(Path("/usr/sbin/cupsfilter").exists(),
                         "native macOS cupsfilter unavailable")
    def test_coregraphics_copy_collation_integration(self):
        pdf = self.work / "synthetic.pdf"
        for size, (_, _, _, expected) in STOCK.items():
            pdf.write_bytes(pdf_fixture(size))
            original = []
            for collate, counts in [("False", [2, 2]), ("True", [1, 1, 1, 1])]:
                with self.subTest(size=size, collate=collate):
                    raster = command(["/usr/sbin/cupsfilter", "-p", self.env["PPD"],
                                      "-i", "application/pdf", "-m", "application/vnd.cups-raster",
                                      "-n", "2", "-o", "PageSize=" + size,
                                      "-o", "Collate=" + collate, str(pdf)], env=self.env)
                    self.assertEqual(raster.returncode, 0, raster.stderr.decode(errors="replace"))
                    result = self.run_filter(raster.stdout, copies="2")
                    self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
                    pages = decode_job(result.stdout)
                    self.assertEqual([p["copies"] for p in pages], counts)
                    pixels = [page["pixels"] for page in pages]
                    self.assertTrue(pixels[0] != pixels[1],
                                    "two distinct PDF pages rendered identically")
                    if collate == "False":
                        original = pixels
                    else:
                        self.assertTrue(pixels == original * 2, "collation changed page order")
                    for page in pages:
                        self.assertIn(expected, page["commands"])
                        self.assertGreater(sum(byte != 255 for byte in page["pixels"]), 100)


class PackagingContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = release.work
        cls.source = release.source
        cls.version = release.version
        cls.package = release.package
        cls.expanded = release.expanded
        cls.raw = cls.work / "raw"
        cls.raw.mkdir()
        for name in ["Payload", "Scripts"]:
            result = command(["/usr/bin/tar", "-xOf", str(cls.package), name])
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace"))
            (cls.raw / name).write_bytes(result.stdout)
        cls.payload = cls.expanded / "Payload"
        cls.expected_files = {
            "Library/Printers/SP420Native/rastertosp420": 0o755,
            "Library/Printers/SP420Native/idprt-sp420-native.ppd": 0o644,
            "Library/Printers/SP420Native/LICENSE": 0o644,
            "Library/Printers/SP420Native/uninstall.sh": 0o755,
        }
        cls.expected_dirs = {".", "Library", "Library/Printers", "Library/Printers/SP420Native"}

    def test_payload_is_an_explicit_allowlist_without_links(self):
        files, dirs = set(), {"."}
        for path in self.payload.rglob("*"):
            self.assertFalse(path.is_symlink(), str(path.relative_to(self.payload)))
            relative = path.relative_to(self.payload).as_posix()
            mode = path.stat().st_mode
            if stat.S_ISREG(mode):
                files.add(relative)
                self.assertEqual(stat.S_IMODE(mode), self.expected_files.get(relative))
            elif stat.S_ISDIR(mode):
                dirs.add(relative)
                self.assertEqual(stat.S_IMODE(mode), 0o755)
            else:
                self.fail("package contains a special filesystem object")
        self.assertEqual(files, set(self.expected_files))
        self.assertEqual(dirs, self.expected_dirs)
        # Full expansion merges AppleDouble resource entries into xattrs. Check
        # the actual archive names too, so hidden metadata cannot evade this
        # allowlist merely because pkgutil presents a cleaned filesystem view.
        for archive, expected in [("Payload", self.expected_dirs | set(self.expected_files)),
                                  ("Scripts", {"preinstall", "postinstall"})]:
            result = command(["/usr/bin/tar", "-tf", str(self.raw / archive)])
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            names = {name.removeprefix("./").rstrip("/") or "."
                     for name in result.stdout.decode().splitlines()}
            if archive == "Scripts":
                names.discard(".")
            self.assertEqual(names, expected)

    def test_bom_records_only_root_owned_expected_paths(self):
        result = command(["/usr/bin/lsbom", "-p", "fmug", str(self.expanded / "Bom")])
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        entries = {}
        for line in result.stdout.decode().splitlines():
            name, mode, uid, gid = line.split("\t")
            name = name.removeprefix("./")
            self.assertEqual(uid, "0", "package ownership must be root, not the build account")
            self.assertEqual(gid, "0", "package group ownership must be wheel")
            entries[name] = int(mode, 8)
        self.assertEqual(set(entries), self.expected_dirs | set(self.expected_files))
        for name, mode in entries.items():
            expected = self.expected_files.get(name, 0o755)
            self.assertEqual(stat.S_IMODE(mode), expected)
            self.assertFalse(mode & (stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX))

    def test_package_metadata_and_scripts_are_expected(self):
        info = ET.parse(self.expanded / "PackageInfo").getroot()
        self.assertEqual(info.attrib["identifier"],
                         "io.github.krn65.idprt-sp420-macos-native-driver")
        self.assertEqual(info.attrib["version"], self.version)
        # pkgbuild omits the attribute for its default root destination.
        self.assertEqual(info.attrib.get("install-location", "/"), "/")
        self.assertEqual(info.attrib["auth"], "root")
        self.assertEqual(info.attrib["relocatable"], "false")
        self.assertEqual(int(info.find("payload").attrib["numberOfFiles"]),
                         len(self.expected_dirs) + len(self.expected_files))
        scripts = self.expanded / "Scripts"
        self.assertEqual({p.name for p in scripts.iterdir()}, {"preinstall", "postinstall"})
        for name in ["preinstall", "postinstall"]:
            path = scripts / name
            self.assertFalse(path.is_symlink())
            self.assertEqual(path.read_bytes(), (ROOT / "scripts" / name).read_bytes())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755)
        self.assertEqual((self.payload / "Library/Printers/SP420Native/LICENSE").read_bytes(),
                         (ROOT / "LICENSE").read_bytes())
        # CUPS reports NickName as the queue's make and model; keep it on the release version.
        ppd_path = self.payload / "Library/Printers/SP420Native/idprt-sp420-native.ppd"
        ppd = ppd_path.read_text(encoding="utf-8")
        nicknames = re.findall(r"^\*NickName: .*$", ppd, re.M)
        self.assertEqual(nicknames, [f'*NickName: "iDPRT SP420 Native TSPL, {self.version}"'])

    def test_release_bytes_have_no_absolute_source_or_home_paths(self):
        forbidden = [b"/Users/", bytes(str(self.source), "utf-8"), self.source.name.encode()]
        toc = self.work / "package-toc.xml"
        result = command(["/usr/bin/xar", "--dump-toc=" + str(toc), "-f", str(self.package)])
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        metadata = ET.parse(toc).getroot()
        for tag in ["user", "group", "uid", "gid", "ea"]:
            self.assertEqual(metadata.findall(".//" + tag), [],
                             "unexpected build-account metadata")
        # Inspect expanded contents as well as the compressed archive: searching
        # the archive alone cannot detect private strings inside its payload.
        for path in [self.package, toc, *self.expanded.rglob("*")]:
            if path.is_file() and not path.is_symlink():
                data = path.read_bytes()
                for marker in forbidden:
                    self.assertNotIn(marker, data, path.relative_to(self.work).as_posix())

    def test_release_binary_is_native_and_adhoc_signature_valid(self):
        binary = self.payload / "Library/Printers/SP420Native/rastertosp420"
        result = command(["/usr/bin/lipo", "-archs", str(binary)])
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertEqual(result.stdout.strip(), b"arm64")
        result = command(["/usr/bin/codesign", "--verify", "--strict", str(binary)])
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        uninstall = self.payload / "Library/Printers/SP420Native/uninstall.sh"
        self.assertEqual(uninstall.read_bytes(), (ROOT / "scripts/uninstall.sh").read_bytes())

    def test_published_checksum_matches_package(self):
        checksum = self.package.parent / "SHA256SUMS.txt"
        self.assertEqual(checksum.read_text(encoding="utf-8"),
                         hashlib.sha256(self.package.read_bytes()).hexdigest() + "  " +
                         self.package.name + "\n")

    def test_shell_script_syntax(self):
        for path in sorted((ROOT / "scripts").iterdir()):
            if path.is_file() and path.read_bytes().startswith(b"#!/bin/sh"):
                with self.subTest(script=path.name):
                    result = command(["/bin/sh", "-n", str(path)])
                    self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))

    def queue_check(self, script, **responses):
        # Run only queue decisions with synthetic responses and no real CUPS tools.
        source = (ROOT / "scripts" / script).read_text(encoding="utf-8")
        if script == "postinstall":
            snippet = source[source.index("valid_uri()"):source.index("# Migrate")]
        else:
            snippet = source[source.index("jobs=$("):].split("/bin/rm -f")[0]
        for path in ["/usr/bin/lpstat", "/usr/sbin/lpinfo", "/usr/sbin/lpadmin"]:
            snippet = snippet.replace(path, Path(path).name)
        self.assertNotRegex(snippet.replace("/usr/bin/awk", ""), r"/(?:usr|bin|sbin)/")
        mocks = """
set -eu
queue=iDPRT_SP420_Native
driver_dir=/synthetic
lpstat() {
    case "$*" in
        -o) printf '%s' "${JOBS:-}"; return "${JOB_STATUS:-0}" ;;
        -v) printf '%s' "${DEVICES:-}"; return "${DEVICE_STATUS:-0}" ;;
        *) exit 2 ;;
    esac
}
lpinfo() { printf '%s' "${USB:-}"; }
lpadmin() { printf '%s\\n' "$@"; return "${ADMIN_STATUS:-0}"; }
"""
        return command(["/bin/sh", "-c", mocks + snippet],
                       env={"PATH": "/nonexistent", "LC_ALL": "C", **responses})

    def test_pending_jobs_and_scheduler_failure(self):
        for script in ["preinstall", "uninstall.sh"]:
            for responses, ok in [({}, True), ({"JOB_STATUS": "1"}, False),
                                  ({"JOBS": "iDPRT_SP420_Native-123 user"}, False),
                                  ({"JOBS": "other-1 user\nidprt_sp420_native-2 user"}, False),
                                  ({"JOBS": "iDPRT_SP420_Native_copy-3 user"}, True)]:
                with self.subTest(script=script, responses=responses):
                    result = self.queue_check(script, **responses)
                    self.assertEqual(result.returncode == 0, ok, result.stderr)
                    self.assertFalse(result.stdout)

    def test_uninstall_queue_ownership(self):
        native = "device for iDPRT_SP420_Native: usb://iDPRT/SP420"
        for responses, ok, remove in [
                ({"DEVICES": native}, True, True),
                ({"DEVICES": native, "ADMIN_STATUS": "1"}, False, True),
                ({"DEVICES": "device for iDPRT_SP420: usb://iDPRT/SP420"}, True, False),
                ({"DEVICES": "device for iDPRT_SP420_Native: ipp://other"}, False, False),
                ({"DEVICE_STATUS": "1", "DEVICES": "lpstat: No destinations added."}, True, False),
                ({"DEVICE_STATUS": "1"}, False, False)]:
            with self.subTest(responses=responses):
                result = self.queue_check("uninstall.sh", **responses)
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                self.assertEqual(result.stdout, b"-x\niDPRT_SP420_Native\n" if remove else b"")

    def test_uninstall_forgets_only_this_drivers_receipts(self):
        source = (ROOT / "scripts/uninstall.sh").read_text(encoding="utf-8")
        snippet = source[source.index("# Match by suffix"):]
        snippet = snippet.replace("/usr/sbin/pkgutil", "pkgutil")
        self.assertNotRegex(snippet.replace("/usr/bin/grep", "").replace("/dev/null", ""),
                            r"/(?:usr|bin|sbin)/")
        # The script discards pkgutil output, so record removals on descriptor 3.
        mocks = """
set -eu
exec 3>&1
pkgutil() {
    case "$1" in
        --pkgs) printf '%s\\n' "$RECEIPTS" ;;
        --forget) printf '%s\\n' "$2" >&3; return "${FORGET_STATUS:-0}" ;;
        *) exit 2 ;;
    esac
}
"""
        name = "idprt-sp420-macos-native-driver"
        ours = ["io.github.krn65." + name, "org.example." + name]
        others = ["com.idprt.tspl.printer.mac.driver.Install", ours[0] + "-extra", name]
        for receipts, status, expected in [(others + ours, "0", ours), (ours, "1", ours),
                                           (others, "0", [])]:
            with self.subTest(receipts=receipts, status=status):
                result = command(["/bin/sh", "-c", mocks + snippet],
                                 env={"PATH": "/nonexistent", "LC_ALL": "C",
                                      "RECEIPTS": "\n".join(receipts), "FORGET_STATUS": status})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode().splitlines(),
                                 [*expected, "org.local.sp420.native"])

    def test_install_queue_selection(self):
        usb = "usb://iDPRT/SP420"
        vendor = {"USB": "direct usb://other\ndirect " + usb,
                  "DEVICES": "device for iDPRT_SP420: " + usb + "?serial=V"}
        saved = "device for iDPRT_SP420_Native: "
        for responses, chosen in [({}, None), ({"USB": vendor["USB"]}, usb),
                                  (vendor, usb + "?serial=V"),
                                  ({"DEVICES": f"{vendor['DEVICES']}\n{saved}{usb}?serial=N"},
                                   usb + "?serial=N")]:
            with self.subTest(responses=responses):
                result = self.queue_check("postinstall", **responses)
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = ["-p", "iDPRT_SP420_Native", "-E", "-D", "iDPRT SP420 (Native)",
                            "-v", chosen, "-P", "/synthetic/idprt-sp420-native.ppd",
                            "-o", "printer-is-shared=false"] if chosen else []
                self.assertEqual(result.stdout.decode().splitlines(), expected)
        fresh = self.queue_check("postinstall", DEVICE_STATUS="1",
                                 DEVICES="lpstat: No destinations added.", USB=vendor["USB"])
        self.assertEqual(fresh.returncode, 0, fresh.stderr)
        self.assertIn(usb.encode(), fresh.stdout)
        unavailable = self.queue_check("postinstall", DEVICE_STATUS="1", USB=vendor["USB"])
        self.assertNotEqual(unavailable.returncode, 0)
        self.assertFalse(unavailable.stdout)
        conflict = self.queue_check("postinstall", USB=vendor["USB"],
                                    DEVICES=saved + "ipp://other")
        self.assertNotEqual(conflict.returncode, 0)
        self.assertFalse(conflict.stdout)
        failed = self.queue_check("postinstall", **vendor, ADMIN_STATUS="1")
        self.assertNotEqual(failed.returncode, 0)

    def test_postinstall_uri_validation_without_system_side_effects(self):
        source = (ROOT / "scripts/postinstall").read_text(encoding="utf-8")
        # Extract only the self-contained predicate. Never source or execute the
        # installer, which contains privileged CUPS configuration commands.
        match = re.search(r"^valid_uri\(\) \{\n.*?^\}\n", source, re.M | re.S)
        self.assertIsNotNone(match, "keep the URI predicate independently testable")
        predicate = match.group(0) + '\nvalid_uri "$1"\n'
        valid = ["usb://iDPRT/SP420", "usb://iDPRT/SP420?serial=SYNTHETIC-TEST"]
        invalid = ["", "usb://iDPRT/SP420Other", "usb://Other/SP420", "ipp://iDPRT/SP420",
                   "usb://iDPRT/SP420?x=bad value", "usb://iDPRT/SP420?x=bad\nvalue",
                   "usb://iDPRT/SP420?x=bad\tvalue", "usb://iDPRT/SP420?x=bad\rvalue",
                   "usb://iDPRT/SP420?x=" + "x" * 2048]
        for uri in valid + invalid:
            with self.subTest(uri=uri[:60]):
                result = command(["/bin/sh", "-c", predicate, "uri-test", uri],
                                 env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
                self.assertEqual(result.returncode == 0, uri in valid)

    def test_package_cleaner_preserves_all_file_bytes_on_repeat(self):
        package = self.work / "repeat-clean.pkg"
        shutil.copyfile(self.package, package)
        result = command([sys.executable, str(ROOT / "scripts/clean-package.py"), str(package)])
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        output = self.work / "repeat-clean"
        result = command(["/usr/sbin/pkgutil", "--expand-full", str(package), str(output)])
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        for relative in [*("Payload/" + name for name in self.expected_files),
                         "Scripts/preinstall", "Scripts/postinstall"]:
            self.assertEqual((output / relative).read_bytes(),
                             (self.expanded / relative).read_bytes(), relative)

    def test_package_cleaner_refuses_signed_or_unknown_status_without_mutation(self):
        helper = runpy.run_path(str(ROOT / "scripts/clean-package.py"))
        package = self.work / "signature-refusal.pkg"
        original = self.package.read_bytes()
        package.write_bytes(original)
        for code, output in [(0, b"Status: signed by a certificate\n"),
                             (1, b"Status: invalid signature\n"), (1, b"unrecognized input\n"),
                             (0, b"Status: no signature\n")]:
            with self.subTest(status=output):
                response = subprocess.CompletedProcess([], code, output, b"")
                with mock.patch.dict(helper["clean_package"].__globals__,
                                     {"run": mock.Mock(return_value=response)}) as globals_:
                    with self.assertRaises(ValueError):
                        helper["clean_package"](package)
                    self.assertEqual(globals_["run"].call_count, 1)
                self.assertEqual(package.read_bytes(), original)

    def test_package_cleaner_path_policy(self):
        helper = runpy.run_path(str(ROOT / "scripts/clean-package.py"))
        predicate = helper["is_appledouble"]
        self.assertTrue(predicate("./Library/._metadata"))
        self.assertFalse(predicate("./Library/ordinary-file"))
        for path in ["/Library/absolute", "../outside", "Library/../../outside"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                predicate(path)


if __name__ == "__main__":
    export = sys.argv[1:] == ["--export"]
    if export:
        sys.argv.pop()
    if not export:
        unittest.main(verbosity=2, defaultTest="NativeDriverTests" if SANITIZE else None)
    else:
        with tempfile.TemporaryDirectory(prefix="sp420-package-tests-") as work:
            release = ReleaseBuild(Path(work))
            result = unittest.main(verbosity=2, exit=False).result
            if not result.wasSuccessful():
                sys.exit(1)
            if result.skipped:
                sys.exit("Cannot export with skipped checks")
            release.export()
