# 2. SSH, Wi-Fi and Docker

## Connect over USB

On the host, confirm that USB networking appeared and test the phone's address:

```bash
ip -brief addr
ping -c 3 172.16.42.1
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@172.16.42.1
```

Use your chosen username and the private key created on the host. The first SSH connection asks you to verify the phone's host key. Password authentication may also be available depending on the installation configuration.

On the phone:

```bash
cat /etc/os-release
uname -r
free -h
df -h / /boot
lsblk
```

## Wi-Fi

Set up a persistent Wi-Fi connection while USB SSH still works. This is essential before changing the USB data role because the USB-networking gadget will no longer be available in fixed host mode.

```bash
sudo nmcli radio wifi on
nmcli device wifi list
sudo nmcli --ask device wifi connect 'YOUR_SSID'
ip -4 addr show wlan0
nmcli -f NAME,TYPE,AUTOCONNECT connection show
```

`--ask` prompts for the network password interactively. Note the assigned IPv4 address, then connect from the host using the same SSH key:

```bash
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@PHONE_WIFI_IP
```

Keep the USB cable attached until you confirm the Wi-Fi SSH connection works. On our phone Wi-Fi autoconnect survived reboots. The device wiki documents a potential Wi-Fi firmware crash when disconnecting, so it is worth confirming connection stability during your own tests.

The phone's initial clock may be incorrect if it has been without a working real-time clock. Allow network time synchronization and verify `date` before accessing HTTPS package registries.

## Docker and OpenRC

This section records the first installation. The current systemd server uses Docker and Firewalld as described in [systemd.md](systemd.md), including a successful container and published-port test.

If Docker was not included during pmbootstrap initialization, install it after connecting to the network:

```bash
sudo apk update
sudo apk add docker docker-cli-compose docker-openrc
```

Then enable and start the daemon:

```bash
sudo rc-update add docker default
sudo rc-service docker start
sudo docker info --format 'Docker server {{.ServerVersion}}, storage {{.Driver}}, cgroup {{.CgroupVersion}}'
docker compose version
rc-status
```

The verified result was Docker 29.10.2, `overlayfs`, cgroup version 2, and Compose 5.8.1. The daemon started automatically after reboot.

To verify running a container when the phone has Internet access and a correct clock:

```bash
sudo docker run --rm hello-world
```

This last container test is a suggested follow-up; the installation session verified the daemon and Compose versions but did not pull a container. Use ARM64 images for Jellyfin, Sonarr, Radarr, Prowlarr, qBittorrent, etc. Direct Play is a reasonable target for this device, while media transcoding performance requires separate testing. Docker images can be updated independently with `docker compose pull` followed by `docker compose up -d`.

## Package repositories and updates

Nura v26.12 uses its own device-specific package repository plus Alpine Linux v3.25 `main` and `community`. See the configured URLs and installed packages on your phone:

```bash
cat /etc/apk/repositories
apk policy docker docker-cli-compose linux-postmarketos-qcom-sdm660
sudo apk update
sudo apk upgrade
```

Stable release branches receive fixes and move to a new Alpine base with a Nura release approximately every six months. Nura provides `nura-release-upgrade` for supported release transitions; consult the official release instructions. The experimental DTB modification described in [USB OTG](usb-otg.md) is local to the current kernel and needs to be reapplied or replaced by an upstream fix when upgrading the kernel.

- [Nura packages](https://pkgs.nura.eco/)
- [Alpine packages](https://pkgs.alpinelinux.org/)
- [Nura release schedule](https://docs.nura.eco/pmaports/main/releases.html)
