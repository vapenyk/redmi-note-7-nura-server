#!/usr/bin/env python3
"""Repack a Redmi Note 7 Nura boot image with a fixed-host DTB.

Requires Android platform tools (mkbootimg/unpack_bootimg) and dtc tools
(fdtget/fdtput). Does not communicate with a phone or write block devices.
"""

import argparse
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

USB_NODE = "/soc@0/usb@a8f8800/usb@a800000"


def run(*args):
    return subprocess.check_output(args)


def unpack(image, directory):
    raw = run(
        "unpack_bootimg", "--boot_img", str(image), "--out", str(directory),
        "--format=mkbootimg", "-0",
    )
    # An empty board name is a valid argument. Remove only the terminating NUL.
    if not raw.endswith(b"\0"):
        raise ValueError("Unexpected unpack_bootimg output format.")
    return [part.decode() for part in raw[:-1].split(b"\0")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot", required=True, type=Path, help="Original boot.img")
    parser.add_argument("--dtb", required=True, type=Path, help="Matching original DTB")
    parser.add_argument("--output", required=True, type=Path, help="Patched boot image")
    parser.add_argument("--keep-extcon", action="store_true", help="First, host-only diagnostic variant")
    opts = parser.parse_args()

    original = opts.boot.resolve()
    dtb_file = opts.dtb.resolve()
    output = opts.output.resolve()
    output_dtb = output.with_suffix(".dtb")
    for path in (output, output_dtb):
        if path.exists():
            parser.error(f"Refusing to overwrite {path}")
    for tool in ("unpack_bootimg", "mkbootimg", "fdtget", "fdtput"):
        if not shutil.which(tool):
            parser.error(f"Required tool not found: {tool}")

    original_bytes = original.read_bytes()
    dtb_bytes = dtb_file.read_bytes()
    if len(original_bytes) < 4096 or original_bytes[:8] != b"ANDROID!":
        parser.error("Expected an Android boot image.")
    page_size, header_version = struct.unpack_from("<II", original_bytes, 36)
    if page_size != 4096 or header_version != 0:
        parser.error("Expected lavender boot header v0 with 4096-byte pages.")
    if len(dtb_bytes) < 40 or dtb_bytes[:4] != b"\xd0\x0d\xfe\xed":
        parser.error("Expected a flattened device tree blob.")
    if struct.unpack_from(">I", dtb_bytes, 4)[0] != len(dtb_bytes):
        parser.error("DTB size does not match its header.")

    try:
        with tempfile.TemporaryDirectory(prefix="lavender-otg-") as temporary:
            work = Path(temporary)
            args = unpack(original, work / "original")
            kernel = (work / "original/kernel").read_bytes()
            ramdisk = (work / "original/ramdisk").read_bytes()
            if not kernel.startswith(b"\x1f\x8b") or not kernel.endswith(dtb_bytes):
                raise ValueError("Expected gzip kernel followed by the exact input DTB.")
            if kernel.count(dtb_bytes) != 1:
                raise ValueError("The input DTB must occur exactly once in the kernel payload.")
            current_mode = run("fdtget", "-t", "s", str(dtb_file), USB_NODE, "dr_mode").decode().strip()
            if current_mode != "peripheral":
                raise ValueError(f"Expected original peripheral mode; found {current_mode!r}.")

            patched_dtb = work / "host.dtb"
            shutil.copyfile(dtb_file, patched_dtb)
            run("fdtput", "-t", "s", str(patched_dtb), USB_NODE, "dr_mode", "host")
            if not opts.keep_extcon:
                run("fdtput", "-d", str(patched_dtb), USB_NODE, "extcon")
            assert run("fdtget", "-t", "s", str(patched_dtb), USB_NODE, "dr_mode").strip() == b"host"
            if not opts.keep_extcon:
                properties = run("fdtget", "-p", str(patched_dtb), USB_NODE).splitlines()
                if b"extcon" in properties:
                    raise ValueError("The extcon property was not removed.")

            new_kernel = work / "kernel-host"
            new_kernel.write_bytes(kernel[:-len(dtb_bytes)] + patched_dtb.read_bytes())
            args[args.index("--kernel") + 1] = str(new_kernel)
            staged_boot = work / "boot-host.img"
            run("mkbootimg", *args, "-o", str(staged_boot))

            # Newer mkbootimg may zero the unused second-loader address. Preserve
            # the original header value, as Nura's original image already booted.
            rebuilt = bytearray(staged_boot.read_bytes())
            rebuilt[28:32] = original_bytes[28:32]
            staged_boot.write_bytes(rebuilt)
            changed_header = [i for i, (before, after) in enumerate(
                zip(original_bytes[:page_size], rebuilt[:page_size])
            ) if before != after]
            if any(not (8 <= i < 12 or 576 <= i < 608) for i in changed_header):
                raise ValueError("Unexpected boot header changes; refusing to export.")

            unpack(staged_boot, work / "verify")
            if (work / "verify/kernel").read_bytes() != new_kernel.read_bytes():
                raise ValueError("Repacked kernel or appended DTB verification failed.")
            if (work / "verify/ramdisk").read_bytes() != ramdisk:
                raise ValueError("The original initramfs changed unexpectedly.")
            shutil.copyfile(staged_boot, output)
            shutil.copyfile(patched_dtb, output_dtb)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Error: {error}\n")

    for path in (output, output_dtb):
        print(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path}")
    print("Verified test image created. No phone was flashed.")


if __name__ == "__main__":
    main()
