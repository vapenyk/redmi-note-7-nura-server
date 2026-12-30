#!/bin/sh
set -eu

user=${1:-vapenyk}

for attempt in $(seq 1 30); do
    if ip -4 route show default | grep -q '^default'; then
        break
    fi
    sleep 2
done

apk add --no-progress docker docker-cli-compose docker-openrc
if apk info -e podman >/dev/null; then
    apk del --no-progress podman crun
fi
if ! id -Gn "$user" | tr ' ' '\n' | grep -qx docker; then
    addgroup "$user" docker
fi

sysctl -w net.ipv4.ip_forward=1
rc-update add docker default
rc-service docker start

if [ "$0" = /etc/local.d/qui-gon-docker.start ]; then
    rm -- "$0"
fi
