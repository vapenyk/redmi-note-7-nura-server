# Redmi Note 7 as a Nura Linux home server

A reproducible installation and development log for the Xiaomi Redmi Note 7 (`xiaomi-lavender`). The goal is a headless ARM64 Linux server with Docker, SSH, and external USB storage, eventually suitable for Jellyfin and other home media services.

## Tested configuration

| Component | Result |
| --- | --- |
| Phone | Redmi Note 7, Snapdragon 660, 4 GB RAM / 64 GB storage |
| Display variant | Tianma NT36672A |
| Distribution | Nura v26.12, based on Alpine Linux 3.25 |
| Kernel | `7.2.15-sdm660` |
| Interface / service manager | Console / OpenRC |
| Docker Engine / Compose | 29.10.2 / 5.8.1 |
| USB networking and Wi-Fi SSH | Working |
| USB Host after the DTB modification | Working |
| Powered USB-C adapter + Transcend flash drive | Detected at 480 Mbit/s while charging |
| Simple unpowered OTG adapter | No external device detected during initial host test |
| UGREEN Genesys Logic / ASIX Ethernet docking hub | Charging works; hub and Ethernet did not enumerate on the phone |
| Experimental PM660 Type-C kernel | 7.2.3 test boot: UGREEN hub, flash drive, wired Internet and PD sink + USB host verified; Wi-Fi firmware crashes |

The installed system booted with roughly 226 MiB RAM used before starting Docker, and roughly 274 MiB afterwards. The root filesystem was expanded to about 48.8 GiB (45.5 GiB available shortly after installation). The Docker daemon was verified with OverlayFS and cgroup v2. Media containers and actual streaming performance have not yet been tested.

## Guides

1. [Prepare the host, identify the phone, and install Nura](docs/installation.md)
2. [Enable SSH, Wi-Fi, Docker, and check storage](docs/server.md)
3. [Reproduce the verified USB Host modification](docs/usb-otg.md)
4. [UGREEN investigation and experimental PM660 USB-C kernel](docs/typec-kernel.md)
5. [Apply the OTG source patch and build a complete custom kernel](docs/custom-kernel.md)

The guides use generic usernames, serial numbers, and paths. Substitute your own values. The phone used here already had its bootloader unlocked. Installing Nura replaces Android's boot image and userdata filesystem; it can erase personal data. Make backups before proceeding if you need them.

## References

- [Nura device wiki — Redmi Note 7](https://wiki.nura.eco/wiki/Xiaomi_Redmi_Note_7_(xiaomi-lavender))
- [Nura v26.12 release](https://nura.eco/blog/2026/12/18/v26.12-release/)
- [pmbootstrap documentation](https://docs.nura.eco/pmbootstrap/main/usage.html)
- [Nura packaging repository](https://gitlab.nura.eco/nura/pmaports)
- [SDM660 mainline kernel](https://github.com/sdm660-mainline/linux)
- [ArchWiki — Android Debug Bridge](https://wiki.archlinux.org/title/Android_Debug_Bridge)

This is a community experiment on a device in Nura's testing category. The documented successful tests apply to the specific phone, display variant, kernel, and adapters listed above.
