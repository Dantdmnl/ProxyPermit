#!/usr/bin/env bash
# Install, upgrade, roll back and remove the committed source in a disposable container with systemd.
# Usage: scripts/dev/container_lab.sh debian:13
set -euo pipefail
base="${1:?Give a Debian or Ubuntu image, for example debian:13}"
cd "$(dirname "$0")/../.."
name="proxypermit-lab-$(tr -c 'a-z0-9\n' '-' <<< "$base")-$$"

docker build --quiet --tag "$name" --build-arg "BASE=$base" - <<'DOCKERFILE'
ARG BASE
FROM ${BASE}
ENV container=docker DEBIAN_FRONTEND=noninteractive
# These units belong to a real machine. In a container they fail or touch the host.
RUN for attempt in 1 2 3; do apt-get -o Acquire::Retries=3 update && break; [ "$attempt" != 3 ] || exit 1; sleep 30; done \
 && apt-get -o Acquire::Retries=3 install -y systemd systemd-sysv dbus python3 iproute2 ca-certificates openssl procps \
 && systemctl mask systemd-udevd.service systemd-udevd-kernel.socket systemd-udevd-control.socket systemd-modules-load.service \
    sys-kernel-config.mount sys-kernel-debug.mount getty.target console-getty.service systemd-logind.service \
    systemd-resolved.service systemd-networkd.service systemd-timesyncd.service
STOPSIGNAL SIGRTMIN+3
CMD ["/lib/systemd/systemd"]
DOCKERFILE

cleanup() {
  status=$?
  if [ "$status" != 0 ]; then
    docker exec "$name" sh -c 'systemctl --failed --no-pager; journalctl --no-pager -q -u proxypermit -u tinyproxy | tail -n 20
      ls -la /etc/tinyproxy; timeout 3 tinyproxy -d; journalctl --no-pager -q -k -g apparmor | tail -n 5' || true
  fi
  docker rm --force "$name" > /dev/null || true
  docker rmi "$name" > /dev/null || true
}
trap cleanup EXIT

docker run --detach --name "$name" --hostname lab --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock "$name" > /dev/null
for _ in {1..60}; do
  state="$(docker exec "$name" systemctl is-system-running 2> /dev/null || true)"
  if [ "$state" = running ] || [ "$state" = degraded ]; then break; fi
  sleep 1
done
docker exec "$name" sh -c 'mkdir /root/source; umask 077; hostname > /etc/proxypermit-disposable-vm; . /etc/os-release; echo "$PRETTY_NAME: $(python3 -V)"'
git archive HEAD | docker exec --interactive "$name" tar -x -C /root/source
docker exec --workdir /root/source "$name" python3 scripts/dev/vm_lab.py install
docker exec --workdir /root/source "$name" python3 scripts/dev/vm_lab.py lifecycle
docker exec --workdir /root/source "$name" bash install.sh --install-dir /opt/proxypermit-vm-lab --uninstall --purge --apply
docker exec "$name" sh -c 'test -z "$(systemctl --failed --no-legend)" && systemctl is-active --quiet tinyproxy && ! test -e /etc/proxypermit/.env'
echo "Install, upgrade, rollback, removal and recovery passed on $base."
