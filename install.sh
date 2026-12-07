#!/usr/bin/env bash
# Derkenar kurulum betiği (CachyOS / Arch, KDE Plasma)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
VENV="$DATA/derkenar/venv"
BIN="$VENV/bin"
HOST_NAME="com.derkenar.host"
CHROME_ID="kaojphbbnooepbdnhhfmjdgcgmomhgna"   # manifest.json'daki "key" alanından türetilir
FIREFOX_ID="derkenar@wizenghar.github.io"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }

# 0) eski adla ("Web Kaydet") yapılmış kurulumdan geçiş: ayarlar, geçmiş ve kısayollar taşınır
OLD_CONF="$CONF/web-kaydet"; OLD_DATA="$DATA/web-kaydet"
if [ -d "$OLD_CONF" ] || [ -d "$OLD_DATA" ] || [ -f "$CONF/autostart/web-kaydet.desktop" ]; then
    say "Eski Web Kaydet kurulumu bulundu, Derkenar'a taşınıyor"
    if [ -x "$OLD_DATA/venv/bin/python" ]; then
        "$OLD_DATA/venv/bin/python" -c "from webkaydet import ipc; ipc.send({'cmd':'quit'}, 1)" 2>/dev/null || true
    fi
    mkdir -p "$CONF/derkenar" "$DATA/derkenar"
    [ -f "$OLD_CONF/config.toml" ] && [ ! -f "$CONF/derkenar/config.toml" ] && cp "$OLD_CONF/config.toml" "$CONF/derkenar/config.toml" && echo "   ayarlar taşındı"
    [ -f "$OLD_DATA/history.jsonl" ] && [ ! -f "$DATA/derkenar/history.jsonl" ] && cp "$OLD_DATA/history.jsonl" "$DATA/derkenar/history.jsonl" && echo "   kayıt geçmişi taşındı"
    if command -v kreadconfig6 >/dev/null; then
        for kind in file append; do
            cur="$(kreadconfig6 --file kglobalshortcutsrc --group services --group "web-kaydet-$kind.desktop" --key _launch || true)"
            if [ -n "$cur" ]; then
                kwriteconfig6 --file kglobalshortcutsrc --group services --group "derkenar-$kind.desktop" --key _launch "$cur"
                kwriteconfig6 --file kglobalshortcutsrc --group services --group "web-kaydet-$kind.desktop" --key _launch --delete
            fi
        done
    fi
    rm -f "$HOME/.local/bin/web-kaydet" "$CONF/autostart/web-kaydet.desktop" \
          "$DATA/applications/web-kaydet.desktop" "$DATA/applications/web-kaydet-file.desktop" \
          "$DATA/applications/web-kaydet-append.desktop"
    find "$CONF" "$HOME/.mozilla" -path '*ative*essaging*osts/com.webkaydet.host.json' -delete 2>/dev/null || true
    rm -rf "$OLD_DATA/venv"
    rmdir "$OLD_DATA" 2>/dev/null || true
    echo "   eski dosyalar: $OLD_CONF ve $OLD_DATA (yedek olarak bırakıldı, silebilirsiniz)"
fi

# 1) sistem paketleri: wl-clipboard ve sistemin PyQt6'sı
#    (sistem PyQt6'sı KDE'nin Breeze stilini, simgelerini ve renk şemasını kullanır;
#     pip'ten gelen PyQt6 jenerik "Fusion" görünümüyle açılır)
NEED=()
command -v wl-paste >/dev/null || NEED+=(wl-clipboard)
/usr/bin/python3 -c "import PyQt6.QtWidgets" 2>/dev/null || NEED+=(python-pyqt6)
if [ ${#NEED[@]} -gt 0 ]; then
    if command -v pacman >/dev/null; then
        say "Sistem paketleri kuruluyor: ${NEED[*]} (sudo parolası istenebilir)"
        sudo pacman -S --needed --noconfirm "${NEED[@]}"
    else
        warn "Şu paketleri paket yöneticinizle kurun: ${NEED[*]}"
    fi
fi

# 2) Python ortamı (sistem paketlerini görür: PyQt6 sistemden gelir)
say "Python ortamı hazırlanıyor: $VENV"
if [ -f "$VENV/pyvenv.cfg" ] && ! grep -q "include-system-site-packages = true" "$VENV/pyvenv.cfg"; then
    rm -rf "$VENV"       # eski, sistem paketlerini görmeyen ortam
fi
[ -x "$BIN/python" ] || /usr/bin/python3 -m venv --system-site-packages "$VENV"
"$BIN/pip" install -q --upgrade pip >/dev/null
"$BIN/pip" install -q -e "$HERE"

mkdir -p "$HOME/.local/bin"
ln -sf "$BIN/derkenar" "$HOME/.local/bin/derkenar"

# 3) native messaging host manifestleri
say "Tarayıcı köprüsü (native host) kuruluyor"
write_host() {  # $1 = dizin, $2 = allowed_* satırı
    mkdir -p "$1"
    cat > "$1/$HOST_NAME.json" <<EOF
{
  "name": "$HOST_NAME",
  "description": "Derkenar",
  "path": "$BIN/derkenar-host",
  "type": "stdio",
  $2
}
EOF
    echo "   $1/$HOST_NAME.json"
}
FF_LINE="\"allowed_extensions\": [\"$FIREFOX_ID\"]"
CR_LINE="\"allowed_origins\": [\"chrome-extension://$CHROME_ID/\"]"
# Firefox: köprü dosyalarını sadece ~/.mozilla/native-messaging-hosts ve sistem klasöründe arar
# (profil ~/.config/mozilla'ya taşınmış olsa bile; Mozilla bug 2005167). ~/.mozilla'yı kendimiz
# oluşturmuyoruz, çünkü Firefox profil konumuna karar verirken ona bakabilir. Bu durumda
# sistem genelindeki klasörü kullanıyoruz (sudo gerekir).
if [ -d "$HOME/.mozilla" ]; then
    write_host "$HOME/.mozilla/native-messaging-hosts" "$FF_LINE"
elif [ -d "$CONF/mozilla" ]; then
    TMP_HOST="$(mktemp -d)"
    write_host "$TMP_HOST" "$FF_LINE" >/dev/null
    say "Firefox köprüsü sistem klasörüne yazılıyor (sudo parolası istenebilir)"
    sudo install -Dm644 "$TMP_HOST/$HOST_NAME.json" "/usr/lib/mozilla/native-messaging-hosts/$HOST_NAME.json"
    echo "   /usr/lib/mozilla/native-messaging-hosts/$HOST_NAME.json"
    rm -rf "$TMP_HOST"
    rm -f "$CONF/mozilla/native-messaging-hosts/$HOST_NAME.json"   # Firefox burayı okumuyor
fi
for d in "google-chrome" "chromium" "BraveSoftware/Brave-Browser" "BraveSoftware/Brave-Origin" "vivaldi" "microsoft-edge"; do
    [ -d "$CONF/$d" ] && write_host "$CONF/$d/NativeMessagingHosts" "$CR_LINE"
done

# 4) uygulama menüsü, kısayol eylemleri ve otomatik başlatma
say "Uygulama girdileri ve otomatik başlatma"
APPS="$DATA/applications"
mkdir -p "$APPS" "$CONF/autostart"
ICON="$HERE/extension/icons/icon-256.png"
cat > "$APPS/derkenar.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Derkenar
Comment=Seçili metni veya web sayfasını klasöre temiz belge olarak kaydet
Exec=$BIN/derkenar show
Icon=$ICON
Categories=Utility;Office;
Keywords=kaydet;not;markdown;pano;web;
StartupNotify=false
EOF
cat > "$APPS/derkenar-file.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Derkenar: Seçimi ayrı dosyaya kaydet
Exec=$BIN/derkenar save --mode file
Icon=$ICON
NoDisplay=true
StartupNotify=false
X-KDE-Shortcuts=Meta+S
EOF
cat > "$APPS/derkenar-append.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Derkenar: Seçimi tek dosyaya ekle
Exec=$BIN/derkenar save --mode append
Icon=$ICON
NoDisplay=true
StartupNotify=false
X-KDE-Shortcuts=Meta+Shift+S
EOF
cat > "$CONF/autostart/derkenar.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Derkenar
Exec=$BIN/derkenar tray
Icon=$ICON
X-KDE-autostart-after=panel
StartupNotify=false
EOF
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true

# 5) KDE kısayolları (daha önce atanmamışsa)
if command -v kwriteconfig6 >/dev/null; then
    set_shortcut() {  # $1 = desktop dosyası, $2 = tuş, $3 = ad
        local cur
        cur="$(kreadconfig6 --file kglobalshortcutsrc --group services --group "$1" --key _launch || true)"
        if [ -z "$cur" ]; then
            kwriteconfig6 --file kglobalshortcutsrc --group services --group "$1" --key _launch "$2,none,$3"
            echo "   $2 → $3"
        else
            echo "   $3: zaten atanmış ($cur)"
        fi
    }
    say "KDE kısayolları"
    set_shortcut derkenar-file.desktop "Meta+S" "Derkenar: Seçimi ayrı dosyaya kaydet"
    set_shortcut derkenar-append.desktop "Meta+Shift+S" "Derkenar: Seçimi tek dosyaya ekle"
fi

# 6) tepsi uygulamasını (yeniden) başlat: çalışan eski sürüm yeni kodu görmez
if "$BIN/python" -c "from derkenar import ipc; import sys; sys.exit(0 if ipc.send({'cmd':'quit'}, 1) else 1)" 2>/dev/null; then
    say "Çalışan tepsi uygulaması kapatıldı, yeni sürüm başlatılıyor"
    sleep 1
else
    say "Tepsi uygulaması başlatılıyor"
fi
setsid "$BIN/derkenar" tray >/dev/null 2>&1 < /dev/null &

cat <<EOF

$(say "Kurulum tamam.")
  • Tepsi simgesi: Derkenar (oturum açılışında otomatik başlar)
  • Kısayollar: Meta+S (ayrı dosya), Meta+Shift+S (tek dosyaya ekle)
    Kısayollar hemen çalışmazsa oturumu kapatıp açın veya
    Sistem Ayarları → Klavye → Kısayollar'dan kontrol edin.
  • Tarayıcı eklentisi: README.md'deki "Eklentiyi yükleme" bölümüne bakın.
    Klasör: $HERE/extension
EOF
