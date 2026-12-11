#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

if [[ ! -f .env ]]; then
    printf 'Create deploy/.env with BLOG_WEBHOOK_KEY before running this command.\n' >&2
    exit 1
fi

compose=(docker compose --env-file .env -f compose.yaml)
"${compose[@]}" config --quiet

# Read Compose's resolved settings so that shell overrides match the mounted data path.
# Do not print or store the webhook key in the shell.
settings=$("${compose[@]}" config --environment | awk '
    /^BLOG_UID=/ { uid = substr($0, length("BLOG_UID=") + 1) }
    /^BLOG_GID=/ { gid = substr($0, length("BLOG_GID=") + 1) }
    /^BLOG_DATA_DIR=/ { data = substr($0, length("BLOG_DATA_DIR=") + 1) }
    /^BLOG_WEBHOOK_KEY=/ { key = substr($0, length("BLOG_WEBHOOK_KEY=") + 1) }
    END {
        if (length(key) < 32) {
            print "Set BLOG_WEBHOOK_KEY to at least 32 characters in deploy/.env." > "/dev/stderr"
            exit 1
        }
        print (uid == "" ? "999" : uid)
        print (gid == "" ? "996" : gid)
        print (data == "" ? "./data" : data)
    }
')
mapfile -t values <<< "$settings"
uid=${values[0]}
gid=${values[1]}
data_dir=${values[2]}

if [[ ! "$uid" =~ ^[0-9]+$ || ! "$gid" =~ ^[0-9]+$ ]]; then
    printf 'BLOG_UID and BLOG_GID must be numeric.\n' >&2
    exit 1
fi

if [[ ! -d "$data_dir" ]]; then
    if (( EUID != 0 )); then
        printf 'Run with sudo to initialize the data directory.\n' >&2
        exit 1
    fi
    install -d -o "$uid" -g "$gid" -m 755 -- "$data_dir"
fi

printf 'Starting the deployment service…\n'
"${compose[@]}" up -d --wait --wait-timeout 90 deploy
"${compose[@]}" exec -T deploy python3 -B /deploy.py sync

printf 'Starting Nginx and checking the homepage…\n'
"${compose[@]}" up -d --wait --wait-timeout 90 blog
printf 'Blog is ready at '
"${compose[@]}" port blog 80
