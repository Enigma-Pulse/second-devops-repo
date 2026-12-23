#!/bin/sh
set -eu
# The host PID namespace exposes the Linux VM's root on Docker Desktop,
# and the actual Linux root on Docker Engine. No metrics are fabricated.
if [ ! -e /rootfs ]; then ln -s /proc/1/root /rootfs; fi
mkdir -p /var/lib
if [ ! -e /var/lib/docker ]; then ln -s /proc/1/root/var/lib/docker /var/lib/docker; fi
for socket in /proc/1/root/run/containerd/containerd.sock /proc/1/root/run/docker/containerd/containerd.sock; do
    if [ -S "$socket" ]; then
        exec /usr/bin/cadvisor --containerd="$socket" "$@"
    fi
done
exec /usr/bin/cadvisor "$@"
