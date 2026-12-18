#!/bin/bash
set -eu
test -d "$1/Published Kit" && test ! -e /home/kittrial
export DEBIAN_FRONTEND=noninteractive
uname -r
cat /etc/os-release | grep PRETTY_NAME
if [ "$(ps -p 1 -o comm=)" = systemd ]; then
    systemctl is-system-running --wait || true
fi
apt-get -o Acquire::Retries=3 update -qq
apt-get -o Acquire::Retries=3 install --no-install-recommends -y -qq docker.io docker-compose-v2 python3 ca-certificates curl > /tmp/setup.log
useradd -m -s /bin/bash -G docker kittrial
home=/home/kittrial
cp -r "$1/Published Kit" "$home/"
mkdir "$home/check"
cp "$2"/*.py "$home/check/"
chown -R kittrial:kittrial "$home"
chmod 700 "$home"
cd "$home"
if [ "$(ps -p 1 -o comm=)" = systemd ]; then
    systemctl start docker
else
    dockerd > /tmp/docker-trial.log 2>&1 &
fi
for i in $(seq 1 60); do
    if docker info >/dev/null 2>&1; then break; fi
    sleep 2
done
docker version --format '{{.Server.Version}}'
docker compose version
docker info --format 'Engine capabilities {{.MemoryLimit}} {{.SwapLimit}} {{.CgroupVersion}} {{.NCPU}}'
test -z "$(docker ps -aq)"
test -z "$(docker images -aq)"
test -x /mnt/c/Windows/System32/curl.exe
/mnt/c/Windows/System32/curl.exe --version | head -1
exec runuser -u kittrial -- env RUNNER_TEMP="$home" RUNNER_ENVIRONMENT=github-hosted TRIAL_WSL=1 python3 -I -B check/test_install.py "$3"
