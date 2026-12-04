#!/usr/bin/env bash
set -euo pipefail

# One-time setup for an AWS Free Tier EC2 instance (Ubuntu 22.04/24.04 or Amazon Linux 2023).
# Run as root or with sudo: sudo bash deploy/aws/scripts/bootstrap-ec2.sh

APP_DIR="${APP_DIR:-/opt/prooffolio}"
SWAP_SIZE_GB="${SWAP_SIZE_GB:-2}"

echo "[1/4] Configuring ${SWAP_SIZE_GB}G swapfile (protects 1GB t2.micro/t3.micro from OOM)..."
if ! swapon --show | grep -q "/swapfile"; then
  if command -v fallocate >/dev/null 2>&1; then
    fallocate -l "${SWAP_SIZE_GB}G" /swapfile || dd if=/dev/zero of=/swapfile bs=1M count="$((SWAP_SIZE_GB * 1024))"
  else
    dd if=/dev/zero of=/swapfile bs=1M count="$((SWAP_SIZE_GB * 1024))"
  fi
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  if ! grep -q '^/swapfile ' /etc/fstab; then
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
  sysctl -w vm.swappiness=20 >/dev/null || true
  if [ -d /etc/sysctl.d ]; then
    echo 'vm.swappiness=20' > /etc/sysctl.d/99-prooffolio-swap.conf
  fi
else
  echo "Swapfile already active."
fi

echo "[2/4] Installing Docker, Docker Compose plugin, and AWS CLI if missing..."
if [ -f /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
else
  ID="unknown"
fi

if ! command -v docker >/dev/null 2>&1; then
  case "${ID}" in
    amzn)
      dnf update -y
      dnf install -y docker awscli git python3
      systemctl enable --now docker
      mkdir -p /usr/local/lib/docker/cli-plugins
      ARCH="$(uname -m)"
      [ "${ARCH}" = "aarch64" ] && COMPOSE_ARCH="aarch64" || COMPOSE_ARCH="x86_64"
      curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-${COMPOSE_ARCH}" \
        -o /usr/local/lib/docker/cli-plugins/docker-compose
      chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
      ;;
    ubuntu|debian)
      apt-get update -y
      apt-get install -y ca-certificates curl gnupg git python3 unzip
      install -m 0755 -d /etc/apt/keyrings
      curl -fsSL "https://download.docker.com/linux/${ID}/gpg" | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
      chmod a+r /etc/apt/keyrings/docker.gpg
      echo \
        "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${ID} \
        $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
      apt-get update -y
      apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
      systemctl enable --now docker
      ;;
    *)
      echo "Unsupported OS ID=${ID}. Install Docker, Compose v2, Python 3, and AWS CLI manually." >&2
      exit 1
      ;;
  esac
fi

if ! command -v aws >/dev/null 2>&1; then
  ARCH="$(uname -m)"
  curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-${ARCH}.zip" -o /tmp/awscliv2.zip
  unzip -q /tmp/awscliv2.zip -d /tmp
  /tmp/aws/install
  rm -rf /tmp/aws /tmp/awscliv2.zip
fi

echo "[3/4] Creating application directory ${APP_DIR}..."
mkdir -p "${APP_DIR}"
if [ -n "${SUDO_USER:-}" ] && id "${SUDO_USER}" >/dev/null 2>&1; then
  usermod -aG docker "${SUDO_USER}" || true
  chown -R "${SUDO_USER}:${SUDO_USER}" "${APP_DIR}"
fi

echo "[4/4] Bootstrap complete."
echo "Next: clone the repo into ${APP_DIR}, run fetch-ssm-env.sh, then start docker-compose.free-tier.yml."
