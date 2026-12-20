# 4. UGREEN docking hub and experimental Type-C kernel

## USB hardware investigation

The UGREEN dock enumerated successfully on the Omarchy computer:

| USB ID | Device | Host-side driver |
| --- | --- | --- |
| `05e3:0625` | Genesys Logic USB 3.2 hub | `hub` |
| `05e3:0626` | Genesys Logic USB 3.1 hub | `hub` |
| `05e3:0610` | Genesys Logic USB 2.1 companion hubs | `hub` |
| `0b95:1790` | ASIX AX88179B Gigabit Ethernet | `cdc_ncm` |
| `8564:1000` | Transcend JetFlash (attached flash drive) | `usb-storage` |

Use these commands on a Linux host to identify any dock and check the enumerated devices:

```bash
lsusb
lsusb -t
lsblk -d -o NAME,SIZE,TRAN,MODEL
ip -brief link
journalctl -k --since '3 minutes ago'
```

The PC saw the USB 2.0 companion hubs as well as the USB 3.x branches, and the flash drive and Ethernet controller appeared. The SDM660 phone kernel already provides `cdc_ncm` and `ax88179_178a` modules. No external UGREEN hub appeared at all on the phone, so loading an Ethernet-specific driver alone would not solve the observed problem. The phone also reported the normal 480 Mbit/s USB 2.0 speed with a working simple adapter.

Tests with the UGREEN dock included external power connected/disconnected and both USB-C plug orientations. Charging worked when the power supply was connected; hub and Ethernet enumeration remained absent. A likely distinction is the need for proper USB-C/PD power and data-role negotiation on the PM660 PMIC. The subsequent experimental kernel test confirmed the distinction: the dock enumerated with the PM660 Type-C implementation, including simultaneous host data role and sink power role.

## Relevant upstream development

The public [Qualcomm first-generation Type-C RFC](https://lore-kernel.gnuweeb.org/all/20261219095017.2252365-1-gabin278%40gmail.com/T/) discusses USB-C support for PM660 / PMI8998. It reports testing on Redmi Note 7 with an additional VBUS patch. The [PM660/PMI8998 VBUS regulator series](https://kernelthread.org/t/20261121-pmi8998-vbus-v3-0-91ba2e61a877%40ixit.cz) further addresses power sourcing.

The SDM660 mainline contributor's experimental [PM660 Type-C / USB PD branch](https://github.com/sdm660-mainline/linux/tree/alexeymin/7.2-pm660-typec-usbpd) enables the PM660 Type-C node and adds dual power/data roles, VBUS control, and `dr_mode = "otg"` with `usb-role-switch` to the Redmi Note 7 DTS. Its `lavender` changes are separate from the simple fixed-host DTB workaround.

The branch commit selected for the experiment is `7906ea9b50fee65cc6f94233bdb752d0abc3c7e6` (Linux 7.2.3). It is an experimental branch and diverges from the packaged Nura kernel 7.2.15. A test requires a matching kernel, DTB, modules and initramfs. Do not use the 7.2.15 module directory with the 7.2.3 kernel.

## Building the experimental branch

The following compilation was started on an Arch/Omarchy x86-64 host in a separate terminal. The build completed successfully, and the hardware tests below were performed. Keep the verified stable Nura boot image available for recovery. The commands below prepare experimental artifacts and do not install them on the phone.

```bash
sudo pacman -S --needed clang llvm lld bc bison flex make pahole libelf openssl cpio zstd git
mkdir -p ~/nura-lavender/typec-kernel/build
cd ~/nura-lavender/typec-kernel
git clone --depth=1 --single-branch --branch alexeymin/7.2-pm660-typec-usbpd \
  https://github.com/sdm660-mainline/linux.git linux
git -C linux rev-parse HEAD
```

Verify that the branch is the intended commit before using the commands or review any newer branch changes. Obtain the official configuration from the matching Nura pmaports branch, for example:

```bash
curl -fL 'https://gitlab.nura.eco/nura/pmaports/-/raw/v26.12/device/testing/linux-postmarketos-qcom-sdm660/config-postmarketos-qcom-sdm660.aarch64' -o build/.config
linux/scripts/config --file build/.config --set-str LOCALVERSION '-sdm660-typec-test'
linux/scripts/config --file build/.config --disable LOCALVERSION_AUTO
make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= olddefconfig
make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= kernelrelease
nice -n 5 make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= -j12 \
  Image.gz modules qcom/sdm660-xiaomi-lavender-tianma.dtb 2>&1 | tee build.log
make -C linux O="$PWD/build" ARCH=arm64 LLVM=1 LOCALVERSION= \
  INSTALL_MOD_PATH="$PWD/module-stage" INSTALL_MOD_STRIP=1 modules_install
```

Adjust parallelism for your host's memory and CPU; `-j12` was selected for an 18-thread machine with 15 GiB RAM. The shallow Git clone downloaded a few hundred megabytes and the checked-out source tree used about 2.1 GiB. Initial compilation can take tens of minutes and needs additional disk space.

Relevant build outputs are `build/arch/arm64/boot/Image.gz`, `build/arch/arm64/boot/dts/qcom/sdm660-xiaomi-lavender-tianma.dtb`, and matching modules under `module-stage/lib/modules/`. ## Prepare a matching initramfs and temporary boot image

The tested kernel release was `7.2.3-sdm660-typec-test`. Archive the installed modules, excluding the host build/source symlinks:

```bash
tar --exclude='7.2.3-sdm660-typec-test/build' \
    --exclude='7.2.3-sdm660-typec-test/source' \
    -C module-stage/lib/modules -czf modules-7.2.3-typec.tar.gz \
    7.2.3-sdm660-typec-test
sha256sum modules-7.2.3-typec.tar.gz
```

For initramfs generation, we reused the local pmbootstrap device-rootfs chroot. Stage the module archive and `Image.gz` in the chroot's `/tmp/typec-stage/` directory. Inside that **local chroot**, extract the modules into `/usr/lib/modules`, temporarily set `/usr/share/kernel/postmarketos-qcom-sdm660/kernel.release` to `7.2.3-sdm660-typec-test`, and place `Image.gz` at `/tmp/typec-stage/out/vmlinuz`. Run `mkinitfs -d /tmp/typec-stage/out` and restore the original `kernel.release`. The generated initramfs must contain the matching experimental module directory; extract it from the local chroot. Boot-deploy runs in the chroot, where it does not flash the phone.

On the phone, stage the archive via SCP and install the matching modules alongside the stable ones. Verify the archive checksum against the host first:

```bash
sudo tar -xozf ~/modules-7.2.3-typec.tar.gz -C /usr/lib/modules
sudo chown -R root:root /usr/lib/modules/7.2.3-sdm660-typec-test
sudo depmod -a 7.2.3-sdm660-typec-test
sync
find /usr/lib/modules/7.2.3-sdm660-typec-test/kernel -type f -size 0 | wc -l
modinfo -k 7.2.3-sdm660-typec-test -F vermagic ath10k_snoc
```

The result must be zero empty module files and the matching vermagic. Our first attempt omitted `sync` before entering Fastboot, and the subsequent boot found hundreds of empty module files despite the archive being intact. Re-extracting, synchronizing the filesystem and checking the files resolved that failure.

Use `unpack_bootimg --boot_img original-boot.img --out unpacked --format=mkbootimg -0` to retrieve the original boot parameters. Repack with `mkbootimg` using the same arguments, replacing `--kernel` with the concatenation of the new `Image.gz` and new Tianma DTB, and `--ramdisk` with the matching initramfs. Preserve the original command line and filesystem UUIDs. Verify the result by unpacking it again; the header, kernel payload and initramfs must match the intended values. See the fixed-host patch tool for the boot-image layout and header checks. Then use `fastboot boot boot-typec-test.img` for a temporary test.

## Verified UGREEN results

On this temporary kernel, USB gadget networking also worked with the PC. Connecting the powered UGREEN dock initially produced a USB **host** data role but a **source** power role, so the phone discharged. Requesting a role swap by writing `sink` to `/sys/class/typec/port0/power_role` returned `Not supported`. Disconnecting the dock from the phone, leaving its PD charger connected, waiting a few seconds and reconnecting the dock successfully negotiated the desired roles:

```text
power_role: source [sink]
data_role: [host] device
usb_role: host
power_operation_mode: usb_power_delivery
pm660-charger: Charging
```

Both Genesys Logic `05e3:0610` hubs, the Transcend flash drive and the ASIX AX88179B Ethernet controller enumerated at USB 2.0 high speed. The Ethernet link reported 1000 Mbit/s, while its upstream USB connection remains limited to 480 Mbit/s. The PD supply reported a 5 V / 2 A contract; the charger input current was about 0.48 A during the observed test. Verify actual battery charging balance under your intended server workload.

The Ethernet driver reported a randomly assigned MAC address initially, and DHCP stalled. A separate NetworkManager connection using the actual permanent MAC obtained a DHCP lease. Substitute your dock's MAC address and your LAN details below:

```bash
sudo nmcli connection add type ethernet ifname eth0 con-name UGREEN \
  802-3-ethernet.mac-address YOUR_DOCK_MAC \
  802-3-ethernet.cloned-mac-address permanent \
  ipv4.method auto ipv4.route-metric 100 connection.autoconnect-priority 20
sudo nmcli connection up UGREEN
```

The Ethernet route was initially missing from the main route table. On our LAN, assigning route table 254 and explicit on-link/default routes to this profile fixed it after reconnecting the hub. Substitute the DHCP subnet and gateway from your own LAN:

```bash
sudo nmcli connection modify UGREEN ipv4.route-table 254 \
  ipv4.routes "YOUR_LAN_SUBNET,0.0.0.0/0 YOUR_ROUTER_IP"
ip route get 1.1.1.1
ping -I eth0 -c 3 1.1.1.1
```

SSH via the Ethernet address and Internet reachability through `eth0` were verified, with the USB flash drive attached and the phone accepting PD power. Docker was running. However, the experimental 7.2.3 kernel also repeatedly crashed the Wi-Fi firmware (`ath10k_snoc` / modem remoteproc). USB gadget networking recovered diagnostic access, and the test then succeeded over Ethernet with Wi-Fi disconnected. For this reason the experimental boot was kept temporary; a regular reboot returns to the stable fixed-host kernel.
