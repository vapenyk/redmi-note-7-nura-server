# 5. Build your own kernel and carry the USB Host patch forward

There are two ways to apply the verified fixed-host workaround to an ordinary, supported Nura kernel. If the packaged kernel already has the necessary USB drivers, you can modify its DTB and repack the existing boot image in a few seconds. If you want to change kernel code or configuration, apply the source patch and build a new kernel with matching modules and initramfs.

The fixed-host workaround was verified on Nura's `7.2.15-sdm660` kernel. The full custom-kernel build and temporary boot procedure was exercised with the experimental `7.2.3-sdm660-typec-test` kernel. The source patch below was checked against the exact Nura 7.2.15 source file; a separate complete 7.2.15 source rebuild has not been performed in this experiment.

## Fast path: patch an installed normal kernel

After a kernel update, get the **new** boot image and matching DTB from the phone or pmbootstrap output. Check that the new DTB still uses `peripheral` and has the old `extcon` property. An upstream kernel that already implements proper Type-C role switching needs a different approach.

```bash
fdtget -t s new-lavender.dtb /soc@0/usb@a8f8800/usb@a800000 dr_mode
fdtget -p new-lavender.dtb /soc@0/usb@a8f8800/usb@a800000
python3 tools/patch_boot_dtb.py --boot new-boot.img --dtb new-lavender.dtb --output new-boot-otg.img
```

The tool checks that both files belong together, transforms the DTB, preserves the boot header and initramfs, and verifies the resulting image. Test with `fastboot boot new-boot-otg.img` before installing it permanently. See [USB Host installation and recovery](usb-otg.md) for the complete procedure.

## Full rebuild: prerequisites and exact sources

On Arch Linux / Omarchy:

```bash
sudo pacman -S --needed git clang llvm lld bc bison flex make pahole libelf openssl cpio zstd dtc android-tools
```

Find the actual source URL, tag and configuration in the current Nura kernel package rather than assuming that all SDM660 kernels use the same tree:

```bash
pmbootstrap status
# Adjust this path if your pmbootstrap work directory differs.
less ~/.local/var/pmbootstrap/cache_git/pmaports/device/testing/linux-postmarketos-qcom-sdm660/APKBUILD
```

For the tested stable release, the source is the SDM660 mainline fork, tag `v7.2.15-sdm660`. The tag resolves to commit `1bb1c3071574704f29e336a2a78f406a14ad9d12`. It is important to use the Nura kernel configuration for the release you intend to run. If the source or configuration has changed, review the patch before applying it.

```bash
mkdir -p ~/nura-lavender/custom-kernel/build
cd ~/nura-lavender/custom-kernel
git clone --depth=1 --branch v7.2.15-sdm660 https://github.com/sdm660-mainline/linux.git linux
git -C linux rev-parse HEAD
curl -fL 'https://gitlab.nura.eco/nura/pmaports/-/raw/v26.12/device/testing/linux-postmarketos-qcom-sdm660/config-postmarketos-qcom-sdm660.aarch64' -o build/.config
```

Alternatively, copy the configuration from the matching `pmaports` checkout already downloaded by pmbootstrap. The official config includes cgroups, namespaces, OverlayFS, USB dual-role, xHCI, mass storage and the device-specific drivers.

## Apply the source patch

The stable DTB comes from `arch/arm64/boot/dts/qcom/sdm660-xiaomi-lavender-common.dtsi`, shared across the Redmi Note 7 panel variants. The repository includes the exact [source patch](../patches/lavender-fixed-usb-host.patch) for this version.

```bash
# Set this to the location of this documentation repository.
GUIDE=/path/to/redmi-note-7-nura-server
git -C linux apply --check "$GUIDE/patches/lavender-fixed-usb-host.patch"
git -C linux apply "$GUIDE/patches/lavender-fixed-usb-host.patch"
git -C linux diff -- arch/arm64/boot/dts/qcom/sdm660-xiaomi-lavender-common.dtsi
```

The only source changes are in `&usb3_dwc3`: switch `dr_mode` from `peripheral` to `host`, and remove the `extcon = <&extcon_usb>;` line. If a new source release shifts or renames the node, inspect it with `git grep -n 'dr_mode\|extcon_usb' -- arch/arm64/boot/dts/qcom/*lavender*` and adapt the patch. Leave the existing PHY, clock, and connector-related properties alone. This is a fixed host workaround and does not implement full PD negotiation for UGREEN. Never apply it blindly to an experimental kernel that already has `usb-role-switch` and proper Type-C support.

## Configure and build

Use a unique release suffix so the custom modules can coexist with the distribution kernel.

```bash
linux/scripts/config --file build/.config --set-str LOCALVERSION '-sdm660-otg-test'
linux/scripts/config --file build/.config --disable LOCALVERSION_AUTO
make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= olddefconfig
KREL=$(make -s -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= kernelrelease)
printf '%s\n' "$KREL"
set -o pipefail
nice -n 5 make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= -j12 \
  Image.gz modules qcom/sdm660-xiaomi-lavender-tianma.dtb 2>&1 | tee build.log
make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= \
  INSTALL_MOD_PATH="$PWD/module-stage" INSTALL_MOD_STRIP=1 modules_install
```

Use the DTB target for your own display variant (Tianma, Shenchao or BOE). Reduce `-j12` if your host has less memory. `LLVM=1` cross-compiles the ARM64 kernel on an x86-64 host using Clang/LLD. The module-install step strips debug sections, signs and compresses modules according to the kernel config, and generates their dependency metadata. Check the exit status of both build steps before continuing.

Inspect the actual results:

```bash
DTB=build/arch/arm64/boot/dts/qcom/sdm660-xiaomi-lavender-tianma.dtb
fdtget -t s "$DTB" /soc@0/usb@a8f8800/usb@a800000 dr_mode
fdtget -p "$DTB" /soc@0/usb@a8f8800/usb@a800000
ls -lh build/arch/arm64/boot/Image.gz "$DTB"
modinfo -F vermagic "module-stage/lib/modules/$KREL/kernel/drivers/net/wireless/ath/ath10k/ath10k_snoc.ko.zst"
tar --exclude="$KREL/build" --exclude="$KREL/source" \
    -C module-stage/lib/modules -czf custom-modules.tar.gz "$KREL"
sha256sum custom-modules.tar.gz
```

The DTB should say `host` and its DWC3 node should no longer list `extcon`. The module vermagic should begin with the custom release. The gzip-compressed `Image.gz` must be a separate file, without a DTB appended yet.

## Generate the matching Nura initramfs in pmbootstrap

Reuse a successfully built rootfs chroot for the same device, panel variant and Nura release. This avoids touching the live phone's stable kernel metadata. Find its working directory from `pmbootstrap config work`. Set the path below to your actual pmbootstrap work directory:

```bash
PMB_WORK="$HOME/.local/var/pmbootstrap"
STAGE="$PMB_WORK/chroot_rootfs_xiaomi-lavender/tmp/custom-kernel-stage"
mkdir -p "$STAGE"
cp custom-modules.tar.gz "$STAGE/modules.tar.gz"
cp build/arch/arm64/boot/Image.gz "$STAGE/vmlinuz"
printf '%s\n' "$KREL" > "$STAGE/kernel.release.new"
```

Write this temporary preparation script into the rootfs chroot's staging directory:

```bash
cat > "$STAGE/prepare.sh" <<'SH'
#!/bin/sh
set -eu
stage=/tmp/custom-kernel-stage
release=/usr/share/kernel/postmarketos-qcom-sdm660/kernel.release
cp "$release" "$stage/kernel.release.original"
trap 'cp "$stage/kernel.release.original" "$release"' EXIT
tar -xozf "$stage/modules.tar.gz" -C /usr/lib/modules
cat "$stage/kernel.release.new" > "$release"
mkdir -p "$stage/out"
cp "$stage/vmlinuz" "$stage/out/vmlinuz"
mkinitfs -d "$stage/out"
test -s "$stage/out/initramfs"
SH
pmbootstrap chroot -r -- sh /tmp/custom-kernel-stage/prepare.sh
cp "$STAGE/out/initramfs" initramfs-custom
zstdcat initramfs-custom | cpio -it | grep "$KREL" | head
```

Nura's `mkinitfs` selects the module directory based on `kernel.release`. Its normal boot-deploy step copies the generated initramfs to the requested output path; because this runs in the local chroot, it does not write the phone's boot partition. The generated boot image in the staging directory is not used: we assemble the actual test image separately with the correct DTB and existing phone filesystem UUIDs. The trap restores the original `kernel.release` in the chroot.

## Repack and validate the boot image

Copy the current working boot image from the phone over SSH (or use the exact boot image saved earlier for this installation):

```bash
scp -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_IP:/boot/boot.img original-working-boot.img
python3 "$GUIDE/tools/repack_boot_image.py" \
  --boot original-working-boot.img \
  --kernel build/arch/arm64/boot/Image.gz \
  --dtb "$DTB" \
  --initramfs initramfs-custom \
  --output boot-custom.img
unpack_bootimg --boot_img boot-custom.img --out verify-custom --format=info
```

The [repack tool](../tools/repack_boot_image.py) combines the kernel and DTB, replaces the initramfs, preserves the original boot parameters, and verifies the output. It was tested against our experimental kernel artifacts and reproduced the exact image that booted on the phone. It never writes to a block device.

## Install modules and temporarily boot

Make sure Wi-Fi SSH or a functioning USB diagnostic path is available. Transfer the module archive and verify its SHA-256 on the phone against the host. Keep the stable boot image on the PC for recovery.

```bash
scp -i ~/.ssh/nura_lavender_ed25519 custom-modules.tar.gz YOUR_USER@PHONE_IP:~
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_IP
sha256sum ~/custom-modules.tar.gz
# Replace this with the exact release printed earlier by make kernelrelease.
KREL=7.2.15-sdm660-otg-test
sudo tar -xozf ~/custom-modules.tar.gz -C /usr/lib/modules
sudo chown -R root:root "/usr/lib/modules/$KREL"
sudo depmod -a "$KREL"
sync
find "/usr/lib/modules/$KREL/kernel" -type f -size 0 | wc -l
modinfo -k "$KREL" -F vermagic ath10k_snoc
sudo poweroff
```

The count of empty files must be zero. Synchronization before shutdown is important; rebooting abruptly immediately after extraction caused zero-length module files in an earlier test. Enter Fastboot with Volume Down + Power and connect the phone to the PC:

```bash
fastboot devices -l
fastboot getvar product
fastboot getvar unlocked
fastboot boot boot-custom.img
```

Once booted, verify `uname -r`, SSH, Docker, storage and the chosen USB mode. A regular reboot returns to the previously flashed stable boot image. If a temporary boot fails, return to Fastboot and use the original working image. Only after hardware verification should you consider flashing the custom image permanently.

## Keeping the fix through kernel updates

The packaged stable kernel plus the verified binary DTB fix can be updated with the standard Nura package manager, but a new kernel package replaces its DTB. Reapply the binary fix to the new matching boot image and DTB, or carry the source patch in a maintained kernel package. For a custom kernel permanently installed on Nura, also keep its matching module tree, `/usr/share/kernel/postmarketos-qcom-sdm660/kernel.release`, kernel and DTB files in `/boot` consistent with the flashed boot image; otherwise a subsequent initramfs rebuild may regenerate the previous kernel. Packaging the modified kernel through a local pmaports APKBUILD is the maintainable long-term approach. The experiments here kept the full experimental kernel temporary and persisted only the verified fixed-host DTB patch on the stable packaged kernel.

References: [Nura pmbootstrap usage](https://docs.nura.eco/pmbootstrap/main/usage.html), [SDM660 7.2.15 source](https://github.com/sdm660-mainline/linux/tree/v7.2.15-sdm660), and [the working UGREEN experimental build](typec-kernel.md).
