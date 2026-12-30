# Qui-Gon — second Redmi Note 7

`qui-gon.local` is the second Xiaomi Redmi Note 7 (`lavender`, Tianma). Its setup is separate from the systemd/Firewalld phone in the main guide.

## Install the stock system

Use the latest stable Nura channel, **v26.12** at the time of this install, with the `xiaomi-lavender` device, `tianma` kernel, `console` UI and **OpenRC**. Set the hostname to `qui-gon` and the user to `vapenyk` (or adjust the examples). Use the stock DTB and boot image. See [the Fastboot installation guide](../../docs/installation.md#flash-the-images) for the image layout and flashing procedure.

For this phone, the source was a stock v26.12 OpenRC image exported by `pmbootstrap`. The root filesystem was personalized before flashing: hostname, Wi-Fi profile, SSH keys and policy, nftables rules, and the Docker/Arcane files. The Android-format `boot.img` was flashed unchanged. After boot, the root filesystem expanded on internal eMMC and the phone advertised `qui-gon.local` over Wi-Fi.

Generate a dedicated key on the laptop before installing:

```sh
ssh-keygen -t ed25519 -f ~/.ssh/qui_gon_ed25519 -C 'laptop-to-qui-gon'
```

Put only the public key in the user's `~/.ssh/authorized_keys`. Verify the phone's SSH host fingerprint from a trusted console or the build image when first connecting. Install [sshd.conf](sshd.conf) as `/etc/ssh/sshd_config.d/00-qui-gon.conf` to disable root and password-based SSH access.

## OpenRC and network

Connect to Wi-Fi through NetworkManager. Enable `avahi-daemon`, `sshd` and `nftables` in OpenRC's `default` runlevel. Install [nftables.nft](nftables.nft) as `/etc/nftables.nft`; it allows SSH and mDNS on Wi-Fi, plus SSH over the stock USB gadget for setup. Docker manages the rules for published container ports in its own tables.

Install [daemon.json](daemon.json) in `/etc/docker/daemon.json` and [forwarding.conf](forwarding.conf) in `/etc/sysctl.d/90-qui-gon-docker.conf`. Run [`provision-docker.sh`](provision-docker.sh) as root to install the Alpine Docker packages, add the user to `docker`, and enable Docker in OpenRC. Reconnect as the user to pick up the new group.

## Arcane

Copy [compose.yaml](compose.yaml) to `~/docker/arcane/compose.yaml` as the Docker user. In `~/docker/arcane`, create the private `.env` and start Compose as that user:

```sh
cd ~/docker/arcane
umask 077
{
    printf 'ARCANE_PUID=%s\n' "$(id -u)"
    printf 'ARCANE_PGID=%s\n' "$(id -g)"
    printf 'ARCANE_ENCRYPTION_KEY=%s\n' "$(openssl rand -base64 32)"
} > .env

docker compose up -d
docker compose ps
```

Open `http://qui-gon.local:3552`. The initial administrator is `arcane`; copy the generated password with `docker compose cp arcane:/app/data/initial-admin-password .` and change it on first login. Arcane uses a fresh named volume, and Docker handles container restart after boot.

Verified on this phone: stock kernel `7.2.15-sdm660`, Wi-Fi SSH with the dedicated laptop key, root SSH rejected, Avahi and nftables started, Docker `29.10.2`, Compose `5.8.1`, and Arcane `v3.5.1` returning HTTP 200 over Wi-Fi.
