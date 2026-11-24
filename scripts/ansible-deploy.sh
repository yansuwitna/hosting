#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/.." && pwd)"
ansible_dir="${repo_root}/deploy/ansible"
inventory_file="${ansible_dir}/inventory.yml"

# shellcheck source=/dev/null
source "${script_dir}/lib-distro.sh"

usage() {
    cat <<'EOF'
Usage: ./scripts/ansible-deploy.sh [COMMAND]

Otomatisasi konfigurasi Hosting Panel lintas VPS dari VPS Master menggunakan Ansible.

Commands:
  install-ansible   Pasang Ansible di VPS Master (otomatis deteksi Debian/Ubuntu/RHEL/Arch/openSUSE)
  init              Salin inventory.example.yml -> inventory.yml (jika belum ada)
  single            Deploy Skenario 1 (1 VPS 1 Domain) atau Skenario 2 (1 VPS Banyak Domain)
  cluster           Deploy Skenario 3 (Banyak VPS: VPS 1 Master + VPS 2/3/... Worker Nodes)
  update            Update kode & worker di seluruh VPS sekaligus
  healthcheck       Jalankan healthcheck pada seluruh VPS
  -h, --help        Tampilkan bantuan ini

Jika dijalankan tanpa argumen pada terminal interaktif, menu pilihan akan ditampilkan.
EOF
}

ensure_ansible_installed() {
    if command -v ansible-playbook >/dev/null 2>&1; then
        return 0
    fi
    if [[ ${EUID} -ne 0 ]]; then
        echo "Ansible belum terpasang. Jalankan sebagai root agar bisa memasang Ansible otomatis." >&2
        exit 1
    fi
    detect_distro_info
    echo "Memasang Ansible pada ${OS_PRETTY} (${OS_FAMILY})..."
    case "${OS_FAMILY}" in
        debian)
            export DEBIAN_FRONTEND=noninteractive
            apt-get update
            apt-get install -y --no-install-recommends ansible rsync openssh-client
            ;;
        rhel)
            if command -v dnf >/dev/null 2>&1; then
                dnf install -y epel-release || true
                dnf install -y ansible-core rsync openssh-clients
            else
                yum install -y epel-release || true
                yum install -y ansible rsync openssh-clients
            fi
            ;;
        arch)
            pacman -Syu --noconfirm --needed ansible rsync openssh
            ;;
        suse)
            zypper --non-interactive install ansible rsync openssh
            ;;
        *)
            echo "Error: Tidak dapat memasang Ansible otomatis di distro ini. Pasang 'ansible' secara manual." >&2
            exit 1
            ;;
    esac
}

ensure_inventory() {
    if [[ ! -f "${inventory_file}" ]]; then
        cp "${ansible_dir}/inventory.example.yml" "${inventory_file}"
        chmod 0600 "${inventory_file}"
        echo "File ${inventory_file} berhasil dibuat dari template."
        echo "Silakan edit IP VPS, domain, dan cluster_agent_token di ${inventory_file} lalu jalankan ulang perintah ini."
        exit 0
    fi
}

run_playbook() {
    local playbook="$1"
    shift || true
    ensure_ansible_installed
    ensure_inventory
    (
        cd "${ansible_dir}"
        ansible-playbook -i "${inventory_file}" "playbooks/${playbook}" "$@"
    )
}

cmd="${1:-}"
if [[ -z "${cmd}" && -t 0 ]]; then
    echo "=== Hosting Panel Ansible Deployer ==="
    echo "  1) Deploy Skenario 1 / 2 — Single VPS (1 Domain atau Banyak Domain)"
    echo "  2) Deploy Skenario 3     — Multi-VPS Cluster (VPS 1 Master + VPS 2/3 Worker Nodes)"
    echo "  3) Update Semua VPS      — Sinkronkan kode & worker ke semua VPS"
    echo "  4) Healthcheck Semua VPS — Cek kesehatan Master & semua Worker Nodes"
    echo "  5) Inisialisasi inventory.yml"
    echo "  6) Pasang Ansible saja"
    read -r -p "Pilih menu [1-6]: " choice
    case "${choice}" in
        1) cmd="single" ;;
        2) cmd="cluster" ;;
        3) cmd="update" ;;
        4) cmd="healthcheck" ;;
        5) cmd="init" ;;
        6) cmd="install-ansible" ;;
        *) echo "Pilihan tidak valid." >&2; exit 1 ;;
    esac
fi

case "${cmd}" in
    install-ansible)
        ensure_ansible_installed
        ansible --version | head -n 2
        ;;
    init)
        ensure_inventory
        echo "File ${inventory_file} sudah ada."
        ;;
    single)
        shift || true
        run_playbook "deploy-single.yml" "$@"
        ;;
    cluster)
        shift || true
        run_playbook "deploy-cluster.yml" "$@"
        ;;
    update)
        shift || true
        run_playbook "update-all.yml" "$@"
        ;;
    healthcheck)
        shift || true
        run_playbook "healthcheck-all.yml" "$@"
        ;;
    -h|--help|"")
        usage
        ;;
    *)
        echo "Perintah tidak dikenali: ${cmd}" >&2
        usage >&2
        exit 1
        ;;
esac
