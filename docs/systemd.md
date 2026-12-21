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

## Local hostname and mDNS

Set a short hostname for the server and enable Avahi to advertise it on the local network:

```bash
sudo hostnamectl set-hostname lavender
sudo apk update
sudo apk add avahi
sudo systemctl enable --now avahi-daemon.service
sudo firewall-cmd --permanent --zone=public --add-service=mdns
sudo firewall-cmd --reload
```

From another computer on the LAN with an mDNS resolver, verify the address and SSH connection:

```bash
avahi-resolve-host-name -4 lavender.local
ssh -i ~/.ssh/nura_lavender_ed25519 YOUR_USER@lavender.local
```

We verified that `lavender.local` resolves to the phone's Ethernet address from the host. If the name stops resolving after network changes, inspect Avahi and the assigned interface addresses:

```bash
systemctl status avahi-daemon --no-pager
journalctl -u avahi-daemon -n 20 --no-pager
ip -4 -br addr
sudo systemctl restart avahi-daemon
```

Avahi logged hostname conflicts during interface changes, but resolution worked after restarting the daemon. The public firewall zone on the tested system allows SSH, DHCPv6 client traffic and mDNS. An additional host service port was enabled using Firewalld:

```bash
# Example for a host service listening on TCP 5252.
sudo firewall-cmd --permanent --zone=public --add-port=5252/tcp
sudo firewall-cmd --reload
```

Open a port only when the corresponding host service should be reachable from the local network.

## Check hardware virtualization support

The stock kernel running on the tested phone did not expose KVM. Check the actual kernel build configuration and device node:

```bash
grep -E -i 'vmx|svm|hypervisor' /proc/cpuinfo || true
ls -l /dev/kvm
zcat /proc/config.gz | grep -E '^CONFIG_(KVM|VIRTUALIZATION)(=|_)|^# CONFIG_(KVM|VIRTUALIZATION) is not set'
```

On `7.2.15-sdm660`, the result included `# CONFIG_VIRTUALIZATION is not set`, and `/dev/kvm` was absent. This establishes that the installed kernel lacks KVM support. It does not establish whether the phone's firmware permits access to the hardware virtualization extensions.

## Repeated TTY login prompts and screen blanking

After the system update, the phone's console repeatedly printed `lavender login:` and the screen stayed lit. The installed agetty was from util-linux 2.42.4. The getty service had zero restarts, and reading the virtual console buffer showed 146 visible login prompts.

Util-linux 2.42 introduced a change to agetty's handling of network-address events that can trigger excess login prompt redraws. The phone's Nura `/etc/issue` also contains a terminal escape sequence setting the blanking timeout to five minutes. Reprinting the issue can interfere with idle blanking. We disabled issue rendering in agetty for tty1 and set an explicit one-minute screen blanking timeout.

Inspect the symptoms first:

```bash
agetty --version
systemctl show getty@tty1 -p MainPID -p NRestarts
systemctl status getty@tty1 --no-pager
cat /sys/module/kernel/parameters/consoleblank
cat /sys/class/graphics/fb0/blank
cat /sys/class/backlight/backlight/bl_power
```

Apply this systemd drop-in from a working SSH session. Restarting getty interrupts a local login session on tty1, so finish any work on that console first.

```bash
sudo mkdir -p /etc/systemd/system/getty@tty1.service.d
sudo tee /etc/systemd/system/getty@tty1.service.d/console.conf >/dev/null <<'UNIT'
[Service]
ExecStartPre=/bin/sh -c 'TERM=linux /usr/sbin/setterm --blank 1 </dev/tty1 >/dev/tty1'
ExecStart=
ExecStart=-/usr/bin/agetty --noreset --noissue - ${TERM}
UNIT
sudo systemctl daemon-reload
sudo systemctl restart getty@tty1.service
systemctl status getty@tty1 --no-pager
```

The `--noissue` option disables the issue-file processing path, which also avoids its netlink address monitoring in agetty 2.42.4. Omitting `--noclear` clears the old text when agetty starts. The setterm command establishes a one-minute idle timeout each time the getty starts, including after reboot.

After one minute without local console input, verify:

```bash
cat /sys/class/backlight/backlight/bl_power
systemctl show getty@tty1 -p NRestarts
sudo python3 -c 'from pathlib import Path; print(Path("/dev/vcs1").read_bytes().count(b"login:"))'
```

On our phone, `bl_power` changed from 0 to 4, the console contained one login prompt, and the screen visibly turned off. The getty service remained active with no restarts. The display's reported brightness value remained 2048 even with the backlight powered off, so the power state and visual check were more informative.

To restore the original console behavior, remove only the drop-in created above and reload systemd:

```bash
sudo rm /etc/systemd/system/getty@tty1.service.d/console.conf
sudo systemctl daemon-reload
sudo systemctl restart getty@tty1.service
```

Related upstream report and implementation:

- [util-linux issue #4306](https://github.com/util-linux/util-linux/issues/4306)
- [agetty source in util-linux v2.42.4](https://github.com/util-linux/util-linux/blob/v2.42.4/term-utils/agetty.c)
- [setterm manual](https://man7.org/linux/man-pages/man1/setterm.1.html)

## References

- [Docker with nftables](https://docs.docker.com/engine/network/firewall-nftables/)
- [Docker packet filtering and Firewalld integration](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [Firewalld documentation](https://firewalld.org/documentation/)
