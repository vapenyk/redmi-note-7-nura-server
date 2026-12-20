#!/usr/bin/env python3
"""Create a temporary-boot image for a custom lavender kernel, DTB and initramfs."""

import argparse
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib

from patch_boot_dtb import run, unpack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot", required=True, type=Path, help="Existing working boot.img")
    parser.add_argument("--kernel", required=True, type=Path, help="New, unappended Image.gz")
    parser.add_argument("--dtb", required=True, type=Path, help="Matching DTB from the new kernel build")
    parser.add_argument("--initramfs", required=True, type=Path, help="Matching Nura initramfs")
    parser.add_argument("--output", required=True, type=Path, help="New boot image")
    opts = parser.parse_args()
    output = opts.output.resolve()
    if output.exists():
        parser.error(f"Refusing to overwrite {output}")

    try:
        original = opts.boot.resolve()
        original_bytes = original.read_bytes()
        if original_bytes[:8] != b"ANDROID!" or len(original_bytes) < 4096:
            raise ValueError("Expected an Android boot image.")
        page_size, header_version = struct.unpack_from("<II", original_bytes, 36)
        if (page_size, header_version) != (4096, 0):
            raise ValueError("Expected lavender header v0 with 4096-byte pages.")

        kernel = opts.kernel.read_bytes()
        dtb = opts.dtb.read_bytes()
        initramfs = opts.initramfs.read_bytes()
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        decoder.decompress(kernel)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("Expected an Image.gz without an appended DTB or trailing data.")
        if len(dtb) < 40 or dtb[:4] != b"\xd0\x0d\xfe\xed" or struct.unpack_from(">I", dtb, 4)[0] != len(dtb):
            raise ValueError("Invalid DTB or unexpected trailing data.")
        if not initramfs:
            raise ValueError("The initramfs is empty.")

        with tempfile.TemporaryDirectory(prefix="lavender-kernel-") as temporary:
            work = Path(temporary)
            args = unpack(original, work / "original")
            combined = work / "Image.gz-dtb"
            combined.write_bytes(kernel + dtb)
            args[args.index("--kernel") + 1] = str(combined)
            args[args.index("--ramdisk") + 1] = str(opts.initramfs.resolve())
            staged = work / "test.img"
            run("mkbootimg", *args, "-o", str(staged))

            # Preserve the original unused second-loader address.
            rebuilt = bytearray(staged.read_bytes())
            rebuilt[28:32] = original_bytes[28:32]
            staged.write_bytes(rebuilt)
            if len(rebuilt) > 64 * 1024 * 1024:
                raise ValueError("Image exceeds the tested 64 MiB boot partition.")
            changed_header = [i for i, (before, after) in enumerate(
                zip(original_bytes[:page_size], rebuilt[:page_size])
            ) if before != after]
            if any(not (8 <= i < 12 or 16 <= i < 20 or 576 <= i < 608) for i in changed_header):
                raise ValueError("Unexpected boot header changes.")
            unpack(staged, work / "verify")
            if (work / "verify/kernel").read_bytes() != kernel + dtb:
                raise ValueError("Kernel and DTB verification failed.")
            if (work / "verify/ramdisk").read_bytes() != initramfs:
                raise ValueError("Initramfs verification failed.")
            shutil.copyfile(staged, output)
    except (ValueError, OSError, zlib.error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Error: {error}\n")

    print(f"{hashlib.sha256(output.read_bytes()).hexdigest()}  {output}")
    print("Verified boot image created. Test with fastboot boot before flashing.")


if __name__ == "__main__":
    main()
