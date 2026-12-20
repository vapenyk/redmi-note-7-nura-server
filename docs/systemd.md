# 6. Reinstall with systemd, Docker and Firewalld

We migrated the same Redmi Note 7 to a clean Nura v26.12 console installation using systemd 262.2. The stable `7.2.15-sdm660` kernel and the fixed-host Tianma DTB were retained. Docker 29.10.2, Compose 5.8.1, Firewalld and Internet access through the powered USB Ethernet adapter were verified.

## Back up the old installation

A clean reinstall replaces the Linux filesystem inside the Android userdata partition. Save the files and application data you want to keep. On our phone, we kept the Compose manifests and NetworkManager profiles. Container volumes were disposable.

From the old phone over SSH, create separate archives:

```bash
umask 077
tar -czf ~/docker-im.tar.gz -C ~ docker-im
sudo tar -czf /tmp/network-profiles.tar.gz -C /etc/NetworkManager/system-connections .
sudo chown "$(id -u):$(id -g)" /tmp/network-profiles.tar.gz
sudo chmod 600 /tmp/network-profiles.tar.gz
```

Download both archives to a private directory on the PC. Network profiles and Compose environment files may contain passwords or tokens. Keep their permissions restricted and do not commit them to a repository. Save Docker volumes separately if they contain data you want to retain.

The old OpenRC configuration had a custom nftables forward rule to accept DNATed packets arriving from Ethernet:

```nft
table inet filter {
    chain forward {
        iifname "eth*" ct status dnat accept comment "Docker published ports from eth"
    }
}
```

It also had bridge forwarding and established-connection rules. Firewalld's Docker integration replaces these custom rules in the new installation.

## Build the systemd image

Follow the host prerequisites, bootloader and panel checks in [installation.md](installation.md). Use a separate configuration and work directory to preserve the previous build. The following commands assume the original pmbootstrap checkout and configuration are available.

```bash
cd ~/nura-lavender
cp pmbootstrap.cfg systemd.cfg
pmbootstrap -c systemd.cfg config work "$PWD/systemd-work"
pmbootstrap -c systemd.cfg config service_manager systemd
pmbootstrap -c systemd.cfg config extra_packages docker,docker-cli-compose,docker-systemd,firewalld,firewalld-systemd,usbutils,btop,fastfetch,micro,curl
pmbootstrap -c systemd.cfg status
pmbootstrap -c systemd.cfg install
```

If starting from scratch, use `pmbootstrap -c systemd.cfg init` and select stable `v26.12`, vendor `xiaomi`, device `lavender`, the matching panel, console UI, systemd and the package list above. Include your SSH public key. Set the Linux user password when prompted.

The build uses the official prebuilt kernel and packages. In our build, the generated sparse rootfs image was approximately 954 MiB and the boot image approximately 24.7 MiB. The rootfs will expand on first boot.

## Flash and boot

Enter Fastboot (Volume Down + Power) and verify the connected device is the unlocked Redmi Note 7. See [installation.md](installation.md) for the partition checks and vbmeta generation. The flash erases the previous userdata installation.

```bash
fastboot devices -l
fastboot getvar product
fastboot getvar unlocked
pmbootstrap -c systemd.cfg flasher flash_kernel
pmbootstrap -c systemd.cfg flasher flash_rootfs
pmbootstrap -c systemd.cfg flasher flash_vbmeta
fastboot erase dtbo
fastboot reboot
```

We used the direct Fastboot equivalents with a 128 MiB sparse chunk size for userdata:

```bash
fastboot flash boot /path/to/new/boot.img
fastboot -S 128M flash userdata /path/to/new/xiaomi-lavender.img
fastboot flash vbmeta /path/to/verification-disabled-vbmeta.img
fastboot erase dtbo
fastboot reboot
```

Connect over USB at `172.16.42.1` after the system starts. A fresh installation generates a new SSH host key. Verify the new key and use a separate known-hosts file if you retained the old installation's key.

```bash
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@172.16.42.1
cat /proc/1/comm
systemctl --version | head -1
uname -r
systemctl is-active sshd NetworkManager
free -h
df -h /
```

The expected PID 1 is `systemd`. Our initial idle memory usage was about 223 MiB. Restore the Wi-Fi connection using [server.md](server.md) or restore your saved profiles:

```bash
# After transferring the saved archive to your home directory on the new phone:
sudo tar -xozf ~/network-profiles.tar.gz -C /etc/NetworkManager/system-connections
sudo chown root:root /etc/NetworkManager/system-connections/*.nmconnection
sudo chmod 600 /etc/NetworkManager/system-connections/*.nmconnection
sudo nmcli connection reload
sudo nmcli radio wifi on
sudo nmcli connection up 'YOUR_WIFI_PROFILE'
ip -br addr
```

Verify SSH from the PC to the assigned Wi-Fi address before proceeding. If the initial clock is incorrect, allow network time synchronization before connecting to registries.

## Configure Firewalld

The systemd image initially had the standalone nftables service enabled. Firewalld uses the kernel's nftables subsystem and maintains its own rules. Configure SSH access and the USB gadget zone while Firewalld is stopped:

```bash
sudo firewall-offline-cmd --zone=public --add-service=ssh
sudo firewall-offline-cmd --zone=trusted --add-interface=usb0
sudo systemctl disable --now nftables.service
sudo systemctl mask nftables.service
sudo systemctl enable --now firewalld.service
sudo firewall-cmd --state
sudo firewall-cmd --get-active-zones
```

The `usb0` interface is the direct USB networking gadget used for initial setup. The trusted zone permits traffic on this direct cable, including SSH and DHCP. The connected Wi-Fi and USB Ethernet interfaces use the public zone, where SSH is allowed. After the fixed-host OTG patch, the gadget interface disappears and the external adapter is exposed as `eth0`.

## Configure Docker's nftables backend

The first attempt to start Docker with Firewalld failed:

```text
failed to create NAT chain DOCKER: COMMAND_FAILED: INVALID_IPV:
'ipv4' is not a valid backend or is unavailable
```

On this kernel and package combination, Docker's default iptables backend could not initialize through Firewalld. Docker 29 provides a native nftables firewall backend, which worked in our test. Docker documents it as experimental for version 29. This setup uses ordinary bridge networks and Compose.

Create the daemon configuration on the fresh installation. If a daemon configuration already exists, merge the setting into its JSON rather than overwriting other options.

```bash
sudo mkdir -p /etc/docker /etc/systemd/system/docker.service.d
printf '%s\n' '{"firewall-backend":"nftables"}' | sudo tee /etc/docker/daemon.json
printf '%s\n' 'net.ipv4.ip_forward = 1' 'net.ipv6.conf.all.forwarding = 1' | sudo tee /etc/sysctl.d/90-docker-forwarding.conf
sudo sysctl -p /etc/sysctl.d/90-docker-forwarding.conf
printf '%s\n' '[Unit]' 'Wants=firewalld.service' 'After=firewalld.service' | sudo tee /etc/systemd/system/docker.service.d/firewalld.conf
sudo dockerd --validate --config-file=/etc/docker/daemon.json
sudo systemctl daemon-reload
sudo systemctl reset-failed docker.service docker.socket
sudo systemctl enable --now docker.service
sudo docker info --format 'Docker {{.ServerVersion}} / {{.CgroupDriver}} / cgroup {{.CgroupVersion}}'
docker compose version
sudo firewall-cmd --get-active-zones
sudo firewall-cmd --info-policy=docker-forwarding
```

The sysctl settings persist across reboots. The systemd drop-in ensures Firewalld starts before Docker. Docker automatically creates the `docker` Firewalld zone and `docker-forwarding` policy, which permits forwarding to its bridges. The old standalone nftables service and custom forwarding rules are unnecessary in this verified configuration. Published container ports are reachable from the LAN, so publish only the ports you need.

## Verify published ports and container Internet access

We used a disposable ARM64 BusyBox container:

```bash
sudo docker run -d --rm --name nura-network-test -p 18080:8080 busybox:stable \
  sh -c 'mkdir -p /www; echo nura-docker-ok > /www/index.html; httpd -f -p 8080 -h /www'
sudo docker exec nura-network-test nslookup example.com
```

From the PC on the same LAN:

```bash
curl http://PHONE_WIFI_IP:18080/
```

The response was `nura-docker-ok`, and DNS resolution inside the container succeeded. Stop the test container after verification:

```bash
sudo docker stop nura-network-test
```

Restore Compose manifests if you saved them. Review their environment files, ports and volume mappings before running `sudo docker compose up -d` from each project directory. We restored the Arcane and Excalidraw project files without restoring their old volumes.

## Reapply the persistent OTG patch

A fresh rootfs has new filesystem UUIDs. Generate the patched boot image from the **new** systemd installation's boot image and matching panel DTB, using [usb-otg.md](usb-otg.md). Reusing an old boot image may pass stale filesystem UUIDs to the initramfs.

From the host, with the paths from the new pmbootstrap work directory:

```bash
python3 tools/patch_boot_dtb.py \
  --boot /path/to/systemd-work/chroot_rootfs_xiaomi-lavender/boot/boot.img \
  --dtb /path/to/systemd-work/chroot_rootfs_xiaomi-lavender/boot/sdm660-xiaomi-lavender-tianma.dtb \
  --output boot-host-no-extcon.img
```

The script checks the boot image and modifies the USB controller node to set `dr_mode = "host"` and remove `extcon`. It produces a matching DTB alongside the boot image. Keep a copy of the original image. We then followed the persistent installation in [usb-otg.md](usb-otg.md), updating the two DTB locations under `/boot` and writing the generated image to the verified 64 MiB partition with `PARTLABEL=boot`. We verified the exact image SHA-256 from the partition before rebooting.

After reboot, confirm the live device tree and service state:

```bash
cat /proc/1/comm
uname -r
systemctl is-active docker firewalld nftables
systemctl is-enabled docker firewalld nftables
tr -d '\000' </sys/firmware/devicetree/base/soc@0/usb@a8f8800/usb@a800000/dr_mode
test ! -e /sys/firmware/devicetree/base/soc@0/usb@a8f8800/usb@a800000/extcon
lsusb
```

Docker and Firewalld were active and enabled, nftables.service inactive and masked, `dr_mode` was `host`, and `extcon` was absent. The patch is persistent across ordinary reboots. Reapply it to the new boot image whenever a kernel update replaces it, or use the [source patch](custom-kernel.md) when building a custom kernel.

## Wired Ethernet and Wi-Fi on the same LAN

The known working powered USB-C adapter and ASIX AX88179 Ethernet dongle enumerated after reboot. The phone was charging, and NetworkManager created a default `Wired connection 1` for `eth0`.

Initially, Ethernet obtained a DHCP address but the routing table had only the Wi-Fi default route. NetworkManager logged an address conflict involving the phone's own Wi-Fi MAC. Internet pings bound to Ethernet failed.

We configured the ARP behavior of the multihomed host and used the adapter's permanent MAC:

```bash
printf '%s\n' 'net.ipv4.conf.all.arp_ignore = 1' 'net.ipv4.conf.all.arp_announce = 2' | sudo tee /etc/sysctl.d/91-lan-arp.conf
sudo sysctl -p /etc/sysctl.d/91-lan-arp.conf
nmcli connection show
sudo nmcli connection modify 'Wired connection 1' \
  802-3-ethernet.cloned-mac-address permanent ipv4.route-metric 100 connection.zone public
sudo nmcli connection up 'Wired connection 1'
ip -br addr
ip -4 route
nmcli -f GENERAL.IP4-CONNECTIVITY,GENERAL.CONNECTION device show eth0
ping -I eth0 -c 2 -W 3 1.1.1.1
sudo firewall-cmd --get-active-zones
```

Use the actual profile name from `nmcli connection show`. The ARP settings help prevent the phone from answering for one interface's IP on the other interface. NetworkManager initially assigned a high effective route metric while it checked connectivity. Once Ethernet passed the check, its default route had metric 100 and Wi-Fi remained available with metric 600. Ethernet received a new DHCP address and successfully pinged an external IP; SSH worked through both interfaces.

The final system used approximately 319 MiB RAM and had 45.3 GiB of free root filesystem space. The large UGREEN dock still requires the separate experimental Type-C kernel discussed in [typec-kernel.md](typec-kernel.md).

## Fix btop UTF-8 locale over SSH

After reinstalling, `btop` reported `ERROR: No UTF-8 locale detected!`. The `musl-locales` and `musl-locales-lang` packages were already installed and `/etc/locale.conf` contained `LANG=en_US.UTF-8`. However, the interactive SSH login shell had an empty `LANG` and used the POSIX character locale.

Check the system and shell locale:

```bash
localectl status
locale
LANG=en_US.UTF-8 locale charmap
```

The last command should report `UTF-8`. To provide a fallback for the current user's interactive login shells, append this line once to the user's profile on the phone:

```bash
printf '%s\n' 'export LANG=${LANG:-en_US.UTF-8}' >> ~/.profile
. ~/.profile
locale charmap
btop
```

The fallback preserves an explicitly supplied locale. New SSH login shells load it automatically. We verified that the character map was UTF-8 and that btop 1.4.8 rendered normally in an SSH terminal. Existing sessions can reload the profile with `. ~/.profile`.

## References

- [Docker with nftables](https://docs.docker.com/engine/network/firewall-nftables/)
- [Docker packet filtering and Firewalld integration](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [Firewalld documentation](https://firewalld.org/documentation/)
