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

Tests with the UGREEN dock included external power connected/disconnected and both USB-C plug orientations. Charging worked when the power supply was connected; hub and Ethernet enumeration remained absent. A likely distinction is the need for proper USB-C/PD power and data-role negotiation on the PM660 PMIC. This is a hypothesis supported by the current DTB and driver code; UGREEN compatibility with the experimental driver has not yet been verified.

## Relevant upstream development

The public [Qualcomm first-generation Type-C RFC](https://lore-kernel.gnuweeb.org/all/20261219095017.2252365-1-gabin278%40gmail.com/T/) discusses USB-C support for PM660 / PMI8998. It reports testing on Redmi Note 7 with an additional VBUS patch. The [PM660/PMI8998 VBUS regulator series](https://kernelthread.org/t/20261121-pmi8998-vbus-v3-0-91ba2e61a877%40ixit.cz) further addresses power sourcing.

The SDM660 mainline contributor's experimental [PM660 Type-C / USB PD branch](https://github.com/sdm660-mainline/linux/tree/alexeymin/7.2-pm660-typec-usbpd) enables the PM660 Type-C node and adds dual power/data roles, VBUS control, and `dr_mode = "otg"` with `usb-role-switch` to the Redmi Note 7 DTS. Its `lavender` changes are separate from the simple fixed-host DTB workaround.

The branch commit selected for the experiment is `7906ea9b50fee65cc6f94233bdb752d0abc3c7e6` (Linux 7.2.3). It is an experimental branch and diverges from the packaged Nura kernel 7.2.15. A test requires a matching kernel, DTB, modules and initramfs. Do not use the 7.2.15 module directory with the 7.2.3 kernel.

## Building the experimental branch

The following compilation was started on an Arch/Omarchy x86-64 host in a separate terminal. Build and hardware results are pending. Keep the verified stable Nura boot image available for recovery. The commands below prepare experimental artifacts and do not install them on the phone.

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

Relevant build outputs are `build/arch/arm64/boot/Image.gz`, `build/arch/arm64/boot/dts/qcom/sdm660-xiaomi-lavender-tianma.dtb`, and matching modules under `module-stage/lib/modules/`. The next stage is to generate a matching Nura initramfs and assemble a test boot image preserving the root filesystem boot arguments. It will be tested using temporary `fastboot boot` before considering a persistent change. This section will be updated when the test is completed.
