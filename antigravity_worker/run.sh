#!/bin/sh
set -eu
umask 077
for directory in /data/app /data/agent /data/workspaces; do
    test ! -L "$directory"
done
install -d -m 0700 /data/app
install -d -m 0700 -o agy -g agy /data/agent
install -d -m 0711 -o root -g root /data/workspaces
if [ -f /data/options.json ] && [ ! -L /data/options.json ]; then
    chmod 0600 /data/options.json
fi
runuser -u agy -- sh -eu -c '
    umask 077
    skills=/data/agent/.gemini/antigravity-cli/skills
    bundled=/opt/antigravity/skills
    name=home-assistant-best-practices
    mkdir -p "$skills"
    test ! -L "$skills/$name"
    read_ver() {
        sed -n "2,/^---$/s/^[[:space:]]*version:[[:space:]]*//p" "$1" | head -n 1 | tr -cd "0-9"
    }
    bundled_ver=$(read_ver "$bundled/$name/SKILL.md")
    test -n "$bundled_ver"
    installed_ver=""
    if [ -r "$skills/$name/SKILL.md" ]; then
        installed_ver=$(read_ver "$skills/$name/SKILL.md")
    fi
    if [ ! -d "$skills/$name" ] || [ "$installed_ver" != "$bundled_ver" ]; then
        staging=$(mktemp -d "$skills/.install.XXXXXX")
        backup=""
        cleanup() {
            rm -rf -- "$staging"
            if [ -n "$backup" ] && [ ! -e "$skills/$name" ] && [ -e "$backup" ]; then
                mv "$backup" "$skills/$name" || true
            elif [ -n "$backup" ]; then
                rm -rf -- "$backup"
            fi
        }
        trap cleanup EXIT
        cp -R "$bundled/$name" "$staging/$name"
        test -r "$staging/$name/SKILL.md"
        test -r "$staging/$name/references/automation-actions.md"
        test -r "$staging/$name/references/matter.md"
        if [ -e "$skills/$name" ]; then
            backup=$(mktemp -d "$skills/.backup.XXXXXX")
            rmdir "$backup"
            mv "$skills/$name" "$backup"
            mv -nT "$staging/$name" "$skills/$name"
            rm -rf -- "$backup"
            backup=""
            echo "Shared skill updated: $name (v${installed_ver:-unknown} -> v$bundled_ver)"
        else
            mv -nT "$staging/$name" "$skills/$name"
            echo "Shared skill installed: $name (v$bundled_ver)"
        fi
    fi
    test -r "$skills/$name/SKILL.md"
    test -r "$skills/$name/references/automation-actions.md"
    test -r "$skills/$name/references/matter.md"
    echo "Shared skill available: $name (v$bundled_ver)"
'
python /opt/antigravity/connections.py ssh
exec python /opt/antigravity/server.py
