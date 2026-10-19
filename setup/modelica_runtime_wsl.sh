#!/usr/bin/env bash
# Run as root in the existing Ubuntu-22.04 WSL distribution.
# Installs only the requested compiler/library toolchain, never a distribution upgrade.
set -euo pipefail
if [ "$(id -u)" != 0 ]; then echo 'Run this compiler setup as WSL root' >&2; exit 2; fi
. /etc/os-release
if [ "${VERSION_CODENAME}" != jammy ]; then echo 'This pinned setup targets Ubuntu jammy' >&2; exit 2; fi
key=/usr/share/keyrings/cps-openmodelica.gpg
source_file=/etc/apt/sources.list.d/cps-openmodelica.list
repo='deb [arch=amd64 signed-by=/usr/share/keyrings/cps-openmodelica.gpg] https://build.openmodelica.org/apt jammy stable'
stage=$(mktemp -d /tmp/cps-modelica-key.XXXXXX)
curl --fail --location --connect-timeout 20 --max-time 60 https://build.openmodelica.org/apt/openmodelica.asc -o "$stage/key.asc"
gpg --batch --dearmor --output "$stage/key.gpg" "$stage/key.asc"
gpg --show-keys --with-fingerprint "$stage/key.asc"
if [ -f "$key" ]; then cmp "$key" "$stage/key.gpg"; else install -m 0644 "$stage/key.gpg" "$key"; fi
if [ -f "$source_file" ]; then test "$(cat "$source_file")" = "$repo"; else printf '%s\n' "$repo" > "$source_file"; fi
apt-get update -o Dir::Etc::sourcelist="$source_file" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
candidate=$(apt-cache policy omc | awk '/Candidate:/ {print $2}')
case "$candidate" in 1.27.1*) ;; *) echo "Unexpected compiler candidate: $candidate" >&2; exit 3;; esac
DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y "omc=$candidate" omlibrary python3-venv
omc --version
dpkg-query -W omc omc-common libomc libomcsimulation omlibrary
