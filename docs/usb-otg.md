# 3. Fixing USB Host on the stock Nura kernel

## The problem

On Nura v26.12 for Redmi Note 7, USB networking operates in gadget mode but USB OTG is listed as broken. The upstream device tree sets `dr_mode = "peripheral"`. Our live system confirmed this mode, had no external USB devices, and reported `USB-HOST=0`. The installed kernel already has the DWC3 dual-role driver, xHCI host controller and USB mass storage enabled.

Inspect the running phone across Wi-Fi SSH:

```bash
node=/sys/firmware/devicetree/base/soc@0/usb@a8f8800/usb@a800000
tr -d '\000' < "$node/dr_mode"; echo
cat /sys/class/extcon/extcon0/state
lsusb
lsblk -d -o NAME,SIZE,TRAN,MODEL
sudo dmesg -w
```

`lsusb` initially returned `unable to initialize usb spec` and no USB host buses. The first experimental DTB changed `peripheral` to `host`; the two xHCI root hubs appeared, but neither the powered hub nor the unpowered flash adapter enumerated. The successful second experiment also removed the DWC3 `extcon` property, preventing the legacy GPIO-based detection path from influencing the fixed host configuration.

The effective DTS change is:

```diff
 &usb3_dwc3 {
-    dr_mode = "peripheral";
-    extcon = <&extcon_usb>;
+    dr_mode = "host";
 };
```

Some source trees use a common `.dtsi` file for the different display variants. The actual binary node path on our phone was `/soc@0/usb@a8f8800/usb@a800000`. The extcon node itself remains present. This is a fixed host workaround, not a complete USB-C role-switching or Power Delivery implementation.

## Prepare a reversible test boot image

Install `dtc` and `android-tools` on the host. Use the boot image and Tianma DTB from the same currently running kernel and the same installation. You can retrieve them via Wi-Fi SSH:

```bash
mkdir -p ~/nura-lavender/otg-test
cd ~/nura-lavender/otg-test
scp -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_WIFI_IP:/boot/boot.img original-boot.img
scp -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_WIFI_IP:/boot/sdm660-xiaomi-lavender-tianma.dtb original-lavender.dtb
sha256sum original-boot.img original-lavender.dtb
```

For another display variant, use its actual DTB. Alternatively, copy the same files from the pmbootstrap rootfs build directory. Store the working copies on the host so you can restore the boot partition via Fastboot even if Wi-Fi stops working.

The included [patching tool](../tools/patch_boot_dtb.py) reproduces our boot-image modification. It verifies that the original DTB is appended to the kernel payload, changes the mode and removes the old extcon property, repacks the Android boot image with its existing command line and initramfs, and verifies the output. It does not flash your phone.

```bash
python3 /path/to/this/repository/tools/patch_boot_dtb.py \
  --boot original-boot.img \
  --dtb original-lavender.dtb \
  --output boot-host-no-extcon.img
```

To reproduce the first experiment where extcon was retained:

```bash
python3 /path/to/this/repository/tools/patch_boot_dtb.py \
  --boot original-boot.img --dtb original-lavender.dtb \
  --output boot-host-only.img --keep-extcon
```

For inspection, `dtc -I dtb -O dts` converts a DTB into readable DTS text. `unpack_bootimg --format=info` displays the Android boot header. Do not append a second DTB on top of an already appended DTB; the original DTB must be replaced. Our device uses Android boot header version 0, 4096-byte pages, a gzip-compressed kernel with the DTB appended, and a separate zstd initramfs. The tool intentionally validates this expected layout. It preserves the original RAM disk and boot command line (including the root and boot filesystem UUIDs).

## Temporarily boot the image

First verify SSH over Wi-Fi and ensure Wi-Fi autoconnect is enabled. Enter Fastboot by powering off the phone and holding Volume Down + Power, then connect it to the host.

```bash
fastboot devices -l
fastboot getvar product
fastboot getvar unlocked
fastboot boot boot-host-no-extcon.img
```

The temporary boot worked on the tested phone. Some bootloader variants may reject a temporary image; the device wiki describes this limitation. The Wi-Fi connection returns after boot. Because the test kernel uses fixed host mode, disconnect the PC USB cable after Fastboot finishes and attach the powered OTG adapter and flash drive.

```bash
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_WIFI_IP
node=/sys/firmware/devicetree/base/soc@0/usb@a8f8800/usb@a800000
tr -d '\000' < "$node/dr_mode"; echo
lsusb
lsusb -t
lsblk -d -o NAME,SIZE,TRAN,MODEL
cat /sys/class/power_supply/pm660-charger/online
cat /sys/class/power_supply/pm660-charger/status
```

Verified output after removing extcon:

```text
host
Bus 001 Device 002: ID 8564:1000 JetFlash Mass Storage Device
sda  112.6G  usb  Transcend 128GB
1
Charging
```

The flash drive used USB high-speed mode (480 Mbit/s). Both the storage device and charging were verified at the same time. A permanently installed fix survived reboot. The external drive's partition table was visible; no filesystem was formatted, mounted for write access, or benchmarked during this experiment.

## Make the verified image persistent

After a successful temporary boot, the original Android-style boot partition may be updated with the tested image. First retain the original boot image and DTB outside the phone, and verify the identity of the device, the generated image and the boot partition.

The simplest approach uses Fastboot again:

```bash
fastboot devices -l
fastboot getvar product
fastboot flash boot boot-host-no-extcon.img
fastboot reboot
```

This only updates the boot partition. To keep Nura's normal boot-deploy input files consistent with the patched image, copy the generated DTB and boot image to the phone after testing, and install them in `/boot` as shown below. The patch tool creates `boot-host-no-extcon.dtb` next to the output image.

```bash
scp -i ~/.ssh/nura_lavender_ed25519 boot-host-no-extcon.img boot-host-no-extcon.dtb YOUR_USER@PHONE_WIFI_IP:~
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_WIFI_IP
sudo cp -a /boot/boot.img /boot/boot.img.before-otg
sudo cp -a /boot/dtbs/qcom/sdm660-xiaomi-lavender-tianma.dtb /boot/sdm660-xiaomi-lavender-tianma.dtb.before-otg
sudo install -m 0644 ~/boot-host-no-extcon.dtb /boot/dtbs/qcom/sdm660-xiaomi-lavender-tianma.dtb
sudo install -m 0644 ~/boot-host-no-extcon.dtb /boot/sdm660-xiaomi-lavender-tianma.dtb
sudo install -m 0644 ~/boot-host-no-extcon.img /boot/boot.img
sync
```

We used the equivalent on-device boot-deploy write mechanism during our actual installation: resolve `PARTLABEL=boot`, confirm the partition is the expected 64 MiB boot partition (`/dev/mmcblk1p60` on our running mainline kernel), install the exact tested boot image and DTBs, write the boot image to that verified partition, `sync`, and read the same number of bytes back to verify its SHA-256 before rebooting. Prefer Fastboot if you are unsure about block-device paths. **Never write to the entire eMMC device.**

Reboot and repeat the checks with the known working adapter. If a test image fails, enter Fastboot and restore your original backup with `fastboot flash boot original-boot.img`; restore the original files in `/boot` as well if you changed them.

Alpine/Nura kernel package updates replace package-owned DTB files. Reapply an appropriate patch to the new version after verifying the updated source, or use a kernel containing an upstream fix. Do not reuse an old DTB with a different kernel without checking compatibility.

## Why USB-C docks remain problematic

The successful test was a simple powered USB-C adapter with a USB-A flash drive. A UGREEN USB-C docking hub with Genesys Logic hub chips and an ASIX Ethernet chip still only charged the phone. This likely requires proper PM660 Type-C power/data role negotiation. See [the investigation](typec-kernel.md). For applying this patch to a new packaged kernel or building a modified kernel from source, see [the full custom-kernel guide](custom-kernel.md).
