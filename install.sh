#!/usr/bin/env bash
# Cyclone 2 Studio - install, update or remove.
#
#   curl -fsSL https://raw.githubusercontent.com/NiCADitO/cyclone2-studio/main/install.sh | bash
#
# or, from a downloaded copy of the project:
#
#   ./install.sh              install or update, for the current user
#   ./install.sh --uninstall  remove it again (your controller backups are kept)
#   ./install.sh --in-place   run from this folder instead of copying it (for development)
#
# What it changes: the app is copied to ~/.local/share/cyclone2-studio/app,
# a "Cyclone 2 Studio" entry is added to the applications menu, and a
# `cyclone2-studio` command is put in ~/.local/bin. One system file is added,
# a udev rule that lets your user open the controller's settings channel;
# that step, and installing the window libraries if they are missing, asks
# for your password.

set -euo pipefail

REPO="${CYCLONE2_REPO:-NiCADitO/cyclone2-studio}"   # where the app is downloaded from when this script is run on its own
BRANCH="${CYCLONE2_BRANCH:-main}"

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
INSTALL_DIR="$DATA/cyclone2-studio/app"
BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/cyclone2-studio"
DESKTOP="$DATA/applications/cyclone2-studio.desktop"
RULE="70-gamesir-cyclone2.rules"
RULES_DIR="/etc/udev/rules.d"

say() { printf '%s\n' "$*"; }
note() { printf '  ! %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
quoted() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }

as_root() {
  command -v sudo >/dev/null 2>&1 || return 1
  sudo "$@"
}

have_window_libs() {
  python3 -c 'import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")' >/dev/null 2>&1
}

reload_rules() {
  as_root udevadm control --reload-rules && as_root udevadm trigger --subsystem-match=hidraw
}

uninstall() {
  rm -f "$LAUNCHER" "$DESKTOP"
  rm -rf "$INSTALL_DIR"
  if [ -e "$RULES_DIR/$RULE" ]; then
    say "Removing the controller access rule (this needs your password)..."
    if ! { as_root rm -f "$RULES_DIR/$RULE" && reload_rules; }; then
      note "Could not remove $RULES_DIR/$RULE. Delete it yourself if you want it gone."
    fi
  fi
  say "Cyclone 2 Studio has been removed."
  [ -d "$DATA/cyclone2-studio/backups" ] && say "Your controller backups were kept in $DATA/cyclone2-studio/backups"
  return 0
}

MODE=install
case "${1:-}" in
  "") ;;
  --uninstall) MODE=uninstall ;;
  --in-place) MODE=in-place ;;
  -h | --help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) die "unknown option '$1' (try --help)" ;;
esac

[ "$(id -u)" != 0 ] || die "run this as your normal user, without sudo. It asks for your password only when it needs to."

if [ "$MODE" = uninstall ]; then
  uninstall
  exit 0
fi

command -v python3 >/dev/null 2>&1 || die "Python 3 is needed and was not found. Install it with your system's package manager."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || die "Python 3.10 or newer is needed."

# ---- where the app's files come from ---------------------------------------

SOURCE=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  here=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)
  [ -f "$here/cyclone2/app.py" ] && SOURCE="$here"
fi
if [ -z "$SOURCE" ]; then
  [ "$MODE" = install ] || die "--in-place only works from inside the project folder."
  [ -n "$REPO" ] || die "run this from inside the downloaded project folder."
  SOURCE=$(mktemp -d)
  trap 'rm -rf "$SOURCE"' EXIT
  url="https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz"
  say "Downloading Cyclone 2 Studio..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$url" | tar -xz -C "$SOURCE" --strip-components=1
  elif command -v wget >/dev/null 2>&1; then
    wget -qO- "$url" | tar -xz -C "$SOURCE" --strip-components=1
  else
    die "curl or wget is needed to download the app."
  fi
  [ -f "$SOURCE/cyclone2/app.py" ] || die "the download did not contain the app."
fi

# ---- the app itself ---------------------------------------------------------

if [ "$MODE" = in-place ]; then
  APP_DIR="$SOURCE"
else
  APP_DIR="$INSTALL_DIR"
  say "Installing to $APP_DIR"
  rm -rf "$APP_DIR.new"
  mkdir -p "$APP_DIR.new"
  cp -R "$SOURCE/cyclone2" "$SOURCE/udev" "$APP_DIR.new/"
  for extra in README.md LICENSE install.sh; do
    [ -f "$SOURCE/$extra" ] && cp "$SOURCE/$extra" "$APP_DIR.new/"
  done
  find "$APP_DIR.new" -type d -name __pycache__ -prune -exec rm -rf {} +
  rm -rf "$APP_DIR"
  mv "$APP_DIR.new" "$APP_DIR"
fi

mkdir -p "$BIN_DIR" "$(dirname "$DESKTOP")"
cat > "$LAUNCHER" <<LAUNCHER
#!/bin/sh
# Starts Cyclone 2 Studio. Written by its install.sh; run that again to update.
CYCLONE2_STARTED_IN=\$PWD
export CYCLONE2_STARTED_IN
cd $(quoted "$APP_DIR") || exit 1
case "\${1:-}" in
  list | info | monitor | show | backup | backups | restore) exec python3 -m cyclone2 "\$@" ;;
  *) exec python3 -m cyclone2.app "\$@" ;;
esac
LAUNCHER
chmod 755 "$LAUNCHER"

cat > "$DESKTOP" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Cyclone 2 Studio
GenericName=Controller Settings
Comment=Change settings on a GameSir Cyclone 2 controller (unofficial)
Exec="$LAUNCHER"
Icon=$APP_DIR/cyclone2/ui/icon.svg
Terminal=false
Categories=Settings;HardwareSettings;
Keywords=gamepad;controller;gamesir;cyclone;remap;
StartupWMClass=cyclone2-studio
DESKTOP
chmod 644 "$DESKTOP"
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$(dirname "$DESKTOP")" >/dev/null 2>&1 || true
fi

# ---- permission to talk to the controller -----------------------------------

rule_pending=""
if [ -f "$RULES_DIR/$RULE" ] && cmp -s "$APP_DIR/udev/$RULE" "$RULES_DIR/$RULE"; then
  say "Controller access rule is already in place."
else
  say "Adding the controller access rule (this needs your password)..."
  if ! { as_root install -D -m 644 "$APP_DIR/udev/$RULE" "$RULES_DIR/$RULE" && reload_rules; }; then
    rule_pending=1
  fi
fi

# ---- window libraries (optional: without them the app opens in a browser) ----

if ! have_window_libs; then
  packages=""
  if command -v apt-get >/dev/null 2>&1; then
    installer="apt-get install -y"
    packages="python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1"
  elif command -v dnf >/dev/null 2>&1; then
    installer="dnf install -y"
    packages="python3-gobject gtk3 webkit2gtk4.1"
  fi
  if [ -n "$packages" ]; then
    say "Installing the window libraries: $packages (this needs your password)..."
    # shellcheck disable=SC2086  # the package list is meant to split into words
    as_root $installer $packages || true
  fi
fi

# ---- done --------------------------------------------------------------------

say ""
say "Cyclone 2 Studio is installed."
say "Open it from your applications menu, or run: $LAUNCHER"
say "First time: connect the controller (cable or dongle) and hold View + Menu"
say "for 2 seconds until the Home light is green. The app says so if it is not."
if ! have_window_libs; then
  note "The window libraries are not available here, so it will open in your web browser."
fi
if [ -n "$rule_pending" ]; then
  note "The access rule could not be added, so the app cannot reach the controller yet."
  note "Run these, then replug the controller:"
  note "  sudo install -D -m 644 $(quoted "$APP_DIR/udev/$RULE") $RULES_DIR/$RULE"
  note "  sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw"
fi
