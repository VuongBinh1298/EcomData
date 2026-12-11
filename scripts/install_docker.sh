#!/usr/bin/env bash
# Install Docker Engine + compose plugin in WSL Ubuntu (official Docker repo)
set -euo pipefail
sudo -S apt-get update
sudo -S apt-get install -y ca-certificates curl gnupg build-essential
sudo -S install -m 0755 -d /etc/apt/keyrings
sudo -S curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo -S chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo -S tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo -S apt-get update
sudo -S apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo -S usermod -aG docker "$USER"
sudo -S systemctl enable --now docker
echo "Docker installed. Group 'docker' added for $USER (applies to new shells; use 'sg docker -c ...' meanwhile)."
