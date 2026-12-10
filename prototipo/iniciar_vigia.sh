#!/usr/bin/env bash
set -e

config="$HOME/.config/vigia/vigia.env"
proyecto="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ ! -f "$config" || ! -O "$config" ]]; then
    printf 'Crea tu archivo privado en %s antes de ejecutar VIGIA.\n' "$config" >&2
    exit 1
fi

if [[ "$(stat -c '%a' -- "$config")" != 600 ]]; then
    printf 'Protege el archivo con: chmod 600 %s\n' "$config" >&2
    exit 1
fi

if ! bash -n -- "$config" 2>/dev/null; then
    printf 'Revisa la sintaxis del archivo de configuración: %s\n' "$config" >&2
    exit 1
fi

set -a
source "$config"
set +a

cd "$proyecto"
exec "$proyecto/.venv/bin/python" \
    "$proyecto/prototipo/ejecutar_video_telegram_v11.py" "$@"
