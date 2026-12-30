# Redmi Note 7 as a Nura Linux home server

A reproducible installation and development log for the Xiaomi Redmi Note 7 (`xiaomi-lavender`). The goal is a headless ARM64 Linux server with systemd, Docker, Firewalld, SSH, and external USB storage, eventually suitable for Jellyfin and other home media services.

## Tested configuration

| Component | Result |
| --- | --- |
| Phone | Redmi Note 7, Snapdragon 660, 4 GB RAM / 64 GB storage |
| Display variant | Tianma NT36672A |
| Distribution | Nura v26.12, based on Alpine Linux 3.25 |
| Kernel | `7.2.15-sdm660` |
| Interface / service manager | Console / systemd 262.2 (initial installation used OpenRC) |
| Docker Engine / Compose | 29.10.2 / 5.8.1, cgroup v2 with systemd driver |
| Firewall | Firewalld, Docker native nftables backend; published HTTP port verified |
| USB networking and Wi-Fi SSH | Working (USB gadget before the OTG patch) |
| Powered adapter with ASIX AX88179 Ethernet | Working while charging; wired Internet and SSH verified |
| USB Host after the DTB modification | Working |
| Powered USB-C adapter + Transcend flash drive | Detected at 480 Mbit/s while charging |
| Simple unpowered OTG adapter | No external device detected during initial host test |
| UGREEN Genesys Logic / ASIX Ethernet docking hub | Charging works; hub and Ethernet did not enumerate on the phone |
| Experimental PM660 Type-C kernel | 7.2.3 test boot: UGREEN hub, flash drive, wired Internet and PD sink + USB host verified; Wi-Fi firmware crashes |

The current systemd installation used roughly 223 MiB RAM before starting Docker and 319 MiB after reboot with Docker and Firewalld active. The root filesystem expanded to about 48.8 GiB (45.3 GiB available after migration). A disposable HTTP container confirmed that published ports and container DNS work. The initial OpenRC installation used roughly 274 MiB with Docker running. Media containers and actual streaming performance have not yet been tested.

## Guides

1. [Prepare the host, identify the phone, and install Nura](docs/installation.md)
2. [Enable SSH, Wi-Fi, Docker, and check storage](docs/server.md)
3. [Reproduce the verified USB Host modification](docs/usb-otg.md)
4. [UGREEN investigation and experimental PM660 USB-C kernel](docs/typec-kernel.md)
5. [Apply the OTG source patch and build a complete custom kernel](docs/custom-kernel.md)
6. [Reinstall with systemd, Docker and Firewalld, including persistent OTG and wired networking](docs/systemd.md)
   - [Local hostname and mDNS](docs/systemd.md#local-hostname-and-mdns)
   - [Fix repeated TTY login prompts and screen blanking](docs/systemd.md#repeated-tty-login-prompts-and-screen-blanking)
7. [Second phone: Qui-Gon, stock Nura with OpenRC, nftables, Docker and Arcane](devices/qui-gon/README.md)

The guides use generic usernames, serial numbers, and paths. Substitute your own values. The phone used here already had its bootloader unlocked. Installing Nura replaces Android's boot image and userdata filesystem; it can erase personal data. Make backups before proceeding if you need them.

## References

- [Nura device wiki — Redmi Note 7](https://wiki.nura.eco/wiki/Xiaomi_Redmi_Note_7_(xiaomi-lavender))
- [Nura v26.12 release](https://nura.eco/blog/2026/12/18/v26.12-release/)
- [pmbootstrap documentation](https://docs.nura.eco/pmbootstrap/main/usage.html)
- [Nura packaging repository](https://gitlab.nura.eco/nura/pmaports)
- [SDM660 mainline kernel](https://github.com/sdm660-mainline/linux)
- [ArchWiki — Android Debug Bridge](https://wiki.archlinux.org/title/Android_Debug_Bridge)

This is a community experiment on a device in Nura's testing category. The documented successful tests apply to the specific phone, display variant, kernel, and adapters listed above.
