#!/usr/bin/env bash
set -euo pipefail
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
app_dir="$HOME/.local/share/netskydiver-dashboard"
app_file="$app_dir/dashboard.py"
backup_dir="$HOME/.cache/netskydiver-dashboard"
mkdir -p "$backup_dir"
backup=$(mktemp "$backup_dir/dashboard-prima-restyling.XXXXXXXX.py")
cp -- "$app_file" "$backup"
/usr/bin/python3 - "$source_dir/dashboard.py" <<'PY'
import sys
from pathlib import Path
path = Path(sys.argv[1])
compile(path.read_text(), str(path), 'exec')
PY
install -m 644 -- "$source_dir/dashboard.py" "$app_dir/dashboard.py.new"
mv -- "$app_dir/dashboard.py.new" "$app_file"
desktop_dir=$(xdg-user-dir DESKTOP)
launcher="$desktop_dir/NetSkyDiver HUD.desktop"
mkdir -p "$desktop_dir"
install -m 755 -- "$source_dir/NetSkyDiver HUD.desktop" "$launcher"
gio set "$launcher" metadata::trusted true 2>/dev/null || true
pattern='[p]ython3 .*netskydiver-dashboard/dashboard\.py([[:space:]]|$)'
pkill -TERM -f "$pattern" || true
for _ in {1..30}; do
    if ! pgrep -f "$pattern" >/dev/null; then
        break
    fi
    sleep .1
done
nohup /usr/bin/python3 "$app_file" >"$backup_dir/dashboard.log" 2>&1 </dev/null &
new_pid=$!
sleep 2
if ! kill -0 "$new_pid" 2>/dev/null; then
    printf 'Avvio fallito. Consulta %s/dashboard.log\nBackup: %s\n' "$backup_dir" "$backup" >&2
    exit 1
fi
printf 'HUD aggiornato. Backup: %s\n' "$backup"
