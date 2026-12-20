# 1. Installing Nura on Xiaomi Redmi Note 7

## Host prerequisites

This installation was performed from Omarchy (Arch Linux) on an x86-64 computer. Install the Android command-line tools, USB access rules, and the dependencies needed by pmbootstrap:

```bash
sudo pacman -S --needed android-tools android-udev git python openssl multipath-tools qemu-user-static qemu-user-static-binfmt usbutils dtc
```

On Omarchy, `omarchy pkg add` can be used instead of `sudo pacman -S --needed`. If USB access is denied, check the Android udev rules and whether membership in `adbusers` is required on your host; reconnect the phone after changing access rules. A complete Android Studio installation is unnecessary.

The tested pmbootstrap version was 3.13.0 from its official Git repository:

```bash
mkdir -p ~/nura-lavender
cd ~/nura-lavender
git clone --depth=1 https://gitlab.nura.eco/nura/pmbootstrap.git
mkdir -p ~/.local/bin
ln -s "$PWD/pmbootstrap/pmbootstrap.py" ~/.local/bin/pmbootstrap
pmbootstrap --version
```

If a package-manager version is sufficiently current, it can be used instead. Ensure `~/.local/bin` is in your `PATH` or invoke `~/nura-lavender/pmbootstrap/pmbootstrap.py` directly. The tools build images in Alpine chroots and require host administrator privileges during installation.

## Verify the phone and bootloader

Enable Developer options and USB debugging in Android. Connect the phone with a data-capable USB cable and approve its RSA authorization prompt.

```bash
adb devices -l
adb shell getprop ro.product.device
adb shell getprop ro.product.model
adb shell getprop ro.build.version.release
adb shell cat /proc/meminfo | head -3
```

Expected codename: `lavender`. The tested phone reported crDroid Android 11. Android properties describing the bootloader were misleading on this ROM, so the bootloader was checked directly in Fastboot:

```bash
adb reboot bootloader
fastboot devices -l
fastboot getvar product
fastboot getvar unlocked
fastboot oem device-info
fastboot reboot
```

`product` should be `lavender` and `unlocked` should be `yes`. The Xiaomi bootloader must already be unlocked before installation. Consult the device wiki for the official unlocking method if necessary. If multiple devices are connected, pass their verified serial explicitly with `adb -s SERIAL` and `fastboot -s SERIAL`.

## Identify the panel variant

The Redmi Note 7 has at least three panel variants (Tianma, Shenchao and BOE). Choosing the matching Device Tree matters for display and touchscreen operation. A rooted ADB shell is required to access `/proc/cmdline` on some Android ROMs.

On the tested crDroid ROM, enable **Rooted debugging** in Developer options, then:

```bash
adb root
adb wait-for-device
adb shell 'grep -o "mdss_mdp[^ ]*" /proc/cmdline'
```

Example result:

```text
mdss_mdp.panel=1:dsi:0:qcom,mdss_dsi_nt36672a_tianma_fhdplus_video:config0:1:none:cfg:single_dsi
```

Select `tianma` when the string contains `tianma`, or select the matching `shenchao` / `boe` variant. A rooted recovery such as TWRP can also read the command line. The BOE touchscreen may remain unsupported regardless of successful installation.

## Back up partitions (optional, recommended if Android matters)

Rooted ADB can read raw partitions without writing to the phone. Save the bootloader-relevant images to the host. On a rooted recovery, confirm the partition path first; it may vary by ROM.

```bash
mkdir -p ~/nura-lavender/android-backup
adb shell 'ls -l /dev/block/bootdevice/by-name'
for part in boot dtbo vbmeta recovery; do
  adb exec-out cat "/dev/block/bootdevice/by-name/$part" > "$HOME/nura-lavender/android-backup/$part.img"
  adb shell "blockdev --getsize64 /dev/block/bootdevice/by-name/$part"
  stat -c '%n %s' "$HOME/nura-lavender/android-backup/$part.img"
done
```

Compare the byte counts. You can also save `system` in the same way (approximately 3.5 GiB on the tested device). This does not constitute a full personal-data backup; separately save any files you need. Our installation only kept the small partition images because the Android data was disposable.

## Initialize pmbootstrap

The current server uses systemd. For that installation, follow the [systemd migration guide](systemd.md) for service manager and package choices. The original OpenRC configuration is documented below.

Use the stable v26.12 channel and a console interface with OpenRC. This creates a small system suitable for a headless server.

```bash
ssh-keygen -t ed25519 -f ~/.ssh/nura_lavender_ed25519 -C nura-lavender
pmbootstrap init
```

Answer the relevant prompts as follows:

| Prompt | Selection |
| --- | --- |
| Channel | `v26.12` |
| Vendor | `xiaomi` |
| Device codename | `lavender` |
| Kernel | `tianma` (or your actual panel) |
| Username | Your chosen Linux username |
| Audio / Wi-Fi providers | Defaults (`pulseaudio`, `wpa_supplicant`) |
| USB mode | `developer` (USB networking) |
| Interface | `console` |
| Service manager | `openrc` |
| Extra packages | `docker,docker-cli-compose,docker-openrc,usbutils` |
| Timezone / locale | Your preferences |
| Hostname | `nura-lavender` |
| Copy SSH public keys | Yes, if you created the key |
| Build outdated packages | No, when using official unmodified packages |

An SSH public key may be selected precisely before initialization with `pmbootstrap config ssh_key_glob '~/.ssh/nura_lavender_ed25519.pub'` if you have multiple keys. Never copy or upload your private key to the phone or this repository.

```bash
pmbootstrap status
pmbootstrap install
```

Choose a strong password for the phone's Linux user and enter your host sudo password when requested. The tested status reported channel `v26.12`, board `xiaomi-lavender`, architecture `aarch64`, kernel `tianma`, UI `console`, OpenRC. `install` creates a combined partitioned image and an Android-format boot image; it does not yet flash anything. The packaged kernel was `7.2.15-sdm660`.

## Flash the images

Check the battery charge, ensure the data cable is secure, and save the Android data you need. These commands write to the phone's internal boot, userdata and vbmeta partitions and erase dtbo. Never execute them against a different device.

```bash
adb reboot bootloader
fastboot devices -l
fastboot getvar product
fastboot getvar unlocked
pmbootstrap flasher flash_kernel
pmbootstrap flasher flash_rootfs
pmbootstrap flasher flash_vbmeta
fastboot erase dtbo
fastboot reboot
```

The `userdata` partition holds an image containing the Linux boot and root filesystems. Nura automatically expands the root filesystem to use the available partition space on first boot. The blank verification-disabled vbmeta is needed for the custom Android-format kernel; the vendor DTBO overlay can conflict with the mainline DTB, so the device wiki specifies erasing it.

### Equivalent direct Fastboot commands

We used these equivalents with the locally generated images and the Arch host tools. Use `pmbootstrap export` to discover the paths in your own environment. Confirm the kernel boot image, sparse rootfs image and target partition sizes before flashing.

```bash
pmbootstrap export ~/nura-lavender/export
# Examine the export; names may vary between pmbootstrap versions.
ls -lh ~/nura-lavender/export
fastboot getvar partition-size:boot
fastboot getvar partition-size:userdata
fastboot getvar partition-size:vbmeta
avbtool make_vbmeta_image --flags 2 --padding_size 4096 --output vbmeta.img
fastboot flash boot /path/to/generated/boot.img
fastboot flash userdata /path/to/generated/xiaomi-lavender.img
fastboot flash vbmeta vbmeta.img
fastboot erase dtbo
fastboot reboot
```

On the tested phone, boot was 64 MiB, vbmeta 64 KiB, and `userdata` approximately 50.9 GiB. The boot image was about 22.5 MiB and the sparse rootfs image about 854 MiB. One Fastboot sparse transfer took almost 90 seconds for its second block before succeeding. Wait for an explicit success or failure; do not disconnect a cable during a write. If the transfer consistently fails, diagnose the cable and USB port before retrying, and consider smaller Fastboot sparse chunks (`-S 128M`).

## First boot

The console may display a starting message for some time. USB networking usually appears first, followed by SSH. The host should receive `172.16.42.2`; the phone is `172.16.42.1`.

Proceed to [server setup](server.md).
