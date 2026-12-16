#!/usr/bin/env bash
# First-time preparation of a fresh Ubuntu 24.04 VPS (x86-64 or ARM64). Run once, as root:
#   bash deploy/bootstrap-vps.sh
# Installs Docker, age and rclone; 2 GB swap; firewall (SSH, 80, 443); automatic security
# updates; turns off SSH password login when an SSH key is already installed; nightly backup.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
export DEBIAN_FRONTEND=noninteractive

apt-get update -q
apt-get upgrade -y -q
apt-get install -y -q ca-certificates curl git age rclone ufw unattended-upgrades

if ! command -v docker >/dev/null; then
  # Docker's official installer (docs.docker.com/engine/install/ubuntu); x86-64 and ARM64.
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  sysctl -w vm.swappiness=10 >/dev/null
  echo 'vm.swappiness=10' > /etc/sysctl.d/99-acp.conf
fi

ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable

dpkg-reconfigure -f noninteractive unattended-upgrades

if [[ -s /root/.ssh/authorized_keys ]]; then
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' \
    > /etc/ssh/sshd_config.d/99-acp.conf
  systemctl reload ssh || systemctl reload sshd || true
  echo "ssh: password login disabled (key only)"
else
  echo "ssh: no key in /root/.ssh/authorized_keys; password login left as is" >&2
fi

mkdir -p /var/backups/acp && chmod 700 /var/backups/acp
cat > /etc/cron.d/acp-backup <<CRON
# Nightly encrypted backup of the AppSec Control Plane (03:30 server time).
30 3 * * * root $repo/deploy/backup-nightly.sh >> /var/log/acp-backup.log 2>&1
CRON
chmod 644 /etc/cron.d/acp-backup
echo "bootstrap done. Next: deploy/gen-secrets.sh <your-email> (docs/ops/DEPLOY-VPS.md)"
