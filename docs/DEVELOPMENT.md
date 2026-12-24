# Working on Cyclone 2 Studio

Notes for anyone changing the app. To install and use it, see the
[README](../README.md). Before you change anything, read
[DESIGN.md](DESIGN.md): what the owner decided the app should be.

## Run it without installing

From the project folder:

```bash
bin/cyclone2-studio          # the app
python3 -m cyclone2 info     # the command-line tools (list, info, monitor, ...)
```

`./install.sh --in-place` makes the menu entry point at this folder instead
of a copy.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

The tests use a simulated controller (`tests/fake_controller.py`), so they
need no hardware and cannot change a real controller. They also run on
every pull request.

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
- `cyclone2/themes.py` - works out the colours of the Custom theme from its
  three choices, so that it passes the same readability checks as the
  built-in themes
- `cyclone2/service.py` - background thread that owns the controller
- `cyclone2/server.py` - local web API and interface files (127.0.0.1 only)
- `cyclone2/app.py`, `cyclone2/window.py` - start-up and the desktop window
- `cyclone2/ui/` - the interface (plain HTML, CSS and JavaScript)
- `docs/DESIGN.md` - what the app should be, as the owner decided it
- `docs/PROTOCOL.md` - what is known about the protocol, and safety rules
- `docs/screenshots/` - the pictures in the README
- `udev/` - the access rule
- `tests/` - automated tests, run against a simulated controller
- `tools/` - take a picture of any page on the simulated controller, measure
  it, and retake the README pictures
- `install.sh` - installer, updater and uninstaller

## The controller

- USB ids: `3537:1053` by cable, `3537:100b` through the wireless dongle.
- The firmware versions the app has been tried on are listed in
  `cyclone2/compat.py`. Anything else gets the "not tried" warning.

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

## Backup folders

Backups are kept in
`~/.local/share/cyclone2-studio/backups/<serial>/<date-time>/`: the raw
bytes of every block (`*.bin`, what a restore uses), a readable copy
(`*.json`) and a `manifest.json`.

## Seeing and measuring a page

`tools/shoot.py` takes a picture of any page as the app's window draws it,
on the simulated controller:

```bash
python3 tools/shoot.py sticks.png --page sticks --theme ocean --measure
```

`--measure` also prints what `tools/measure.js` finds on the page: text
that is too small or too faint, controls that overlap or are too small to
hit, and anything cut off or sticking out of its card. `--help` lists the
other options: buttons held down, the menu collapsed, no controller
connected, and JavaScript to click through to a state first.

The tool cannot reach a real controller, and it keeps its backups and
choices in a temporary folder that it deletes. It needs the window
libraries and a desktop session, so it is not part of the checks that run
on a pull request.

## Pictures in the README

The pictures in `docs/screenshots/` show the app on the simulated
controller, so no real serial number or folder name appears in them.
Retake them when a change makes them out of date:

```bash
python3 tools/readme_pictures.py
```

This also needs Pillow (the `python3-pil` package). On the same computer
it gives the same files byte for byte every time, so `git status` then
shows which pictures a change really altered. Look at each of those before
committing it.
