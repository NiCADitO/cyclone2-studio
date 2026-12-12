# Cyclone 2 Studio

Change the settings on a GameSir Cyclone 2 controller from Linux. An
independent, unofficial project: GameSir's own tool is Windows-only, so
this talks to the controller's USB settings channel directly. It contains
no GameSir code or artwork.

Checked on a real Cyclone 2 (firmware 3.3.3) on Linux Mint 22, over a USB
cable (`3537:1053`) and through its wireless dongle (`3537:100b`, dongle
firmware 1.1.8).

## What it does

- **Overview** - connection, battery, firmware, and a live tester for every
  button, stick and trigger (what you press next to what the game receives)
- **Buttons** - remap any button to other buttons, keyboard keys or mouse
  buttons (up to three at once), turbo, toggle, a Shift layer, and macros on
  the two back paddles
- **Sticks** - dead zones, response curves, circle or square range, and
  using a stick as the other stick, as direction keys, or as a mouse
- **Triggers** - dead zones, response curves, hair trigger
- **Vibration** - strength of each grip motor, with a test
- **Lighting** - four animation slots of colour frames, brightness, speed,
  sleep timer
- **Motion** - use the tilt and turn sensors as a stick, keys or mouse
- **Backups** - everything on the controller is saved before the first
  change of each session and can be restored with one click
- **Themes** - six looks for the app itself, including a light one and a
  high-contrast one (under Backups & settings)

Four profiles are stored on the controller itself, so settings keep working
in games and on other computers with the app closed.

Not included: firmware updates (use the official Windows app), Bluetooth,
and stick/trigger calibration.

**Other firmware versions.** Everything here was worked out on firmware
3.3.3, and GameSir has released newer versions. If the controller reports a
version that has not been tried, or the dongle does, the app says so in a bar under the profile tabs and beside the
firmware number, and warns before restoring a backup taken on a different
version. It still works as usual; the warning is there because settings
could be shown or saved wrongly. The tried versions are listed in
`cyclone2/compat.py`.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/NiCADitO/cyclone2-studio/main/install.sh | bash
```

That is the whole install. It copies the app into your home folder, adds
**Cyclone 2 Studio** to the applications menu, and asks for your password
once so your user is allowed to talk to the controller. Run the same line
again to update.

To remove it (your backups are kept):

```bash
~/.local/share/cyclone2-studio/app/install.sh --uninstall
```

If you would rather look before you run, download the project and run
`./install.sh` from its folder; it does the same thing.

Used on Linux Mint 22. Written to work on Ubuntu, Fedora and SteamOS as
well, but not yet tried on them. Where the window libraries (GTK 3 and
WebKit2GTK) cannot be installed, the app opens in your web browser instead.

## First use

Connect the controller by cable or dongle and hold **View + Menu** for
about 2 seconds until the Home light is green (Xbox mode). Blue is PS4
mode and red is Switch mode; the settings cannot be reached in those. The
app tells you if the controller is in the wrong mode. Bluetooth is not
supported.

Changes are written to the controller as you make them and read back to
confirm they were stored.

## Command line

```bash
cyclone2-studio                 # the app window
cyclone2-studio --browser       # in your web browser instead
cyclone2-studio list            # is the controller visible and accessible?
cyclone2-studio info            # firmware, battery, active profile
cyclone2-studio monitor 15      # live buttons/sticks/triggers for 15 s
cyclone2-studio show 1          # print profile 1 as JSON (also: 2 3 4 shift light)
cyclone2-studio backup          # save everything stored on the controller
cyclone2-studio backups         # list saved backups
cyclone2-studio restore ID      # write a backup back to the controller
```

Only `restore` writes to the controller. Close the app first: only one
program can use the settings channel at a time. If the command is not
found, it is at `~/.local/bin/cyclone2-studio`.

To run from this folder without installing, use `bin/cyclone2-studio`
(the app) or `python3 -m cyclone2 info` (the tools). `./install.sh
--in-place` makes the menu entry point at this folder instead of a copy.

## Backups

Kept in `~/.local/share/cyclone2-studio/backups/<serial>/<date-time>/`: the
raw bytes of every block (`*.bin`, what a restore uses), a readable copy
(`*.json`) and a `manifest.json`.

The app keeps the newest 20 backups it took by itself for each controller,
plus the very first one (the settings from before the app changed
anything). Backups you make yourself are never removed.

## Still to be checked with the controller in hand

These are written the way the official app writes them and read back
correctly, but nobody has yet watched the controller do them:

- that each button lights up the right spot in the input tester
- which stored colour drives which physical light
- macro recording from the controller, and holding a lighting frame while
  editing
- motion controls
- that settings survive unplugging
- over the dongle: whether Xbox mode is remembered after the controller has
  been switched off completely (it is after the controller only went to
  sleep)

## Layout

- `cyclone2/transport.py` - find the controller, raw packets over hidraw
- `cyclone2/protocol.py` - command payloads and reply decoding
- `cyclone2/profile.py` - stored blocks <-> readable settings (exact round trip)
- `cyclone2/validate.py` - checks on settings before they are written
- `cyclone2/defaults.py` - factory settings, for resets
- `cyclone2/compat.py` - which firmware versions the app has been tried on
- `cyclone2/device.py` - one-call-per-task access (read, verified write, ...)
- `cyclone2/backup.py` - backup folders
- `cyclone2/prefs.py` - the app's own choices (menu, theme), kept in a small
  file in your config folder and never on the controller
- `cyclone2/service.py` - background thread that owns the controller
- `cyclone2/server.py` - local web API and interface files (127.0.0.1 only)
- `cyclone2/app.py`, `cyclone2/window.py` - start-up and the desktop window
- `cyclone2/ui/` - the interface (plain HTML, CSS and JavaScript)
- `docs/PROTOCOL.md` - what is known about the protocol, and safety rules
- `udev/` - the access rule
- `tests/` - automated tests, run against a simulated controller
- `install.sh` - installer, updater and uninstaller

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

The tests use a simulated controller (`tests/fake_controller.py`), so they
need no hardware and cannot change a real controller. They also run on
every pull request.

## Safety

The app never sends the controller's firmware-update commands, keeps a
backup before changing anything, writes only the bytes that changed, and
leaves bytes it does not understand exactly as it found them.

It is still software written without the manufacturer's help, tested on
one controller. Use it at your own risk.

## Licence

MIT, see [LICENSE](LICENSE). Not affiliated with or endorsed by GameSir.
"GameSir" and "Cyclone" are trademarks of their owner and are used here
only to say which controller this works with.

See also [gamesir-cyclone2-linux](https://github.com/MiguelSanzBr/gamesir-cyclone2-linux),
a separate project with the same aim.
