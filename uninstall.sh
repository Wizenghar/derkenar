#!/usr/bin/env bash
# Derkenar'ı kaldırır. Kaydettiğiniz belgelere ve ayarlarınıza dokunmaz.
set -uo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"

"$DATA/derkenar/venv/bin/python" -c "from derkenar import ipc; ipc.send({'cmd':'quit'}, 1)" 2>/dev/null
rm -f "$HOME/.local/bin/derkenar" \
      "$DATA/applications/derkenar.desktop" \
      "$DATA/applications/derkenar-file.desktop" \
      "$DATA/applications/derkenar-append.desktop" \
      "$CONF/autostart/derkenar.desktop"
[ -f /usr/lib/mozilla/native-messaging-hosts/com.derkenar.host.json ] && sudo rm -f /usr/lib/mozilla/native-messaging-hosts/com.derkenar.host.json
find "$CONF" "$HOME/.mozilla" -path '*ative*essaging*osts/com.derkenar.host.json' -delete 2>/dev/null
rm -rf "$DATA/derkenar/venv"
if command -v kwriteconfig6 >/dev/null; then
    for f in derkenar-file.desktop derkenar-append.desktop; do
        kwriteconfig6 --file kglobalshortcutsrc --group services --group "$f" --key _launch --delete
    done
fi
echo "Kaldırıldı. Ayarlar: $CONF/derkenar, geçmiş: $DATA/derkenar (elle silebilirsiniz)."
