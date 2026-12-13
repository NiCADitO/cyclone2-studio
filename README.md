# Cyclone 2 Studio

Change the settings on a GameSir Cyclone 2 controller from Linux.

![The Overview page: a picture of the controller lights up the buttons being pressed, next to live stick and trigger readings](docs/screenshots/overview.png)

GameSir's own tool is Windows-only. Cyclone 2 Studio is an independent,
unofficial app that talks to the controller's USB settings channel
directly. It contains no GameSir code or artwork.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/NiCADitO/cyclone2-studio/main/install.sh | bash
```

That is the whole install. It copies the app into your home folder, adds
**Cyclone 2 Studio** to the applications menu, and asks for your password
once so your user is allowed to talk to the controller. It needs Python
3.10 or newer.

- **Update:** run the same line again.
- **Remove:** run `~/.local/share/cyclone2-studio/app/install.sh --uninstall`.
  Your backups are kept.
- **Look before you run:** download the project and run `./install.sh`
  from its folder. It does the same thing.

## Connect the controller

1. Plug in the controller with a USB cable, or plug in its wireless
   dongle. Bluetooth is not supported.
2. Hold **View + Menu** for about 2 seconds until the Home light is green
   (Xbox mode). Blue is PS4 mode and red is Switch mode; the settings
   cannot be reached in those.
3. Open **Cyclone 2 Studio** from the applications menu.

The app tells you if the controller is missing or in the wrong mode.

## What you can change

![The Buttons page: a labelled tile for every button around a picture of the controller, with the right bumper selected and set to turbo](docs/screenshots/buttons.png)

- **Buttons** - remap a button to other buttons, keyboard keys or mouse
  buttons (up to three at once), turbo, toggle, a Shift layer, and macros
  on the two back paddles. Home and M cannot be changed.
- **Sticks** - dead zones, response curves, circle or square range, and
  using a stick as the other stick, as direction keys, or as a mouse
- **Triggers** - dead zones, response curves, hair trigger
- **Vibration** - strength of each grip motor, with a test
- **Motion** - use the tilt and turn sensors as a stick, keys or mouse
- **Lighting** - four animation slots of colour frames, brightness, speed,
  sleep timer
- **Backups & settings** - backups, report rate, and the app's theme

The **Overview** page (the picture at the top) changes nothing. It shows
connection, battery and firmware, and a live tester for every button,
stick and trigger: what you press next to what the game receives.

Changes are written to the controller as you make them and read back to
confirm they were stored. The controller keeps four profiles itself, so
your settings keep working in games and on other computers with the app
closed. Most pages have a reset button that goes back to factory settings,
and a whole profile can be reset at once.

![The Sticks page: a live view of the stick, with sliders for its dead zones and output range](docs/screenshots/sticks.png)

## Themes and menu

Six ready-made looks for the app itself, including a light one and a
high-contrast one. Choose one under **Backups & settings**.

![The same page in the six themes: Emerald, Ocean, Ember, Amethyst, Daylight and High contrast](docs/screenshots/themes.png)

Or choose **Custom** and make your own: dark or light, a colour to tint
the background, and a highlight colour. The app works out every other
colour from those, and adjusts the highlight when it has to, so text
stays readable.

![The Custom theme's three choices, shown in two custom themes: a dark one with a purple tint and gold highlight, and a light one with a cream tint and teal highlight](docs/screenshots/custom-theme.png)

The **☰** button at the top of the menu collapses it to icons, which
leaves more room for the page. Point at an icon to see its name.

![The Lighting page twice: with the menu expanded, showing an icon and a name for each page, and with the menu collapsed to a narrow strip of icons](docs/screenshots/menu.png)

Both choices are kept on this computer, not on the controller.

## Backups and safety

- Everything stored on the controller is backed up the first time the app
  sees it, and again before the first change of each session. Any backup
  can be put back from the **Backups & settings** page.
- The app keeps the newest 20 backups it took by itself for each
  controller, plus the very first one (the settings from before the app
  changed anything). Backups you make yourself are never removed.
- Backups are kept in `~/.local/share/cyclone2-studio/backups/`.
- The app never sends the controller's firmware-update commands, writes
  only the bytes that changed, and leaves bytes it does not understand
  exactly as it found them.

It is still software written without the manufacturer's help, tested on
one controller. Use it at your own risk.

## What it has been tried on

- **Controller:** one Cyclone 2 on firmware 3.3.3, over a USB cable and
  through its wireless dongle (dongle firmware 1.1.8).
- **Computer:** Linux Mint 22. Written to work on Ubuntu, Fedora and
  SteamOS as well, but not yet tried on them. Where the window libraries
  (GTK 3 and WebKit2GTK) cannot be installed, the app opens in your web
  browser instead.

GameSir has released newer firmware. On a version that has not been tried,
the app still works as usual, but it says so in a bar under the profile
tabs and warns before restoring a backup taken on a different version,
because settings could be shown or saved wrongly.

**Not included:** firmware updates (use the official Windows app),
Bluetooth, and stick or trigger calibration.

**Not yet watched on the controller:** a few things are written the way
the official app writes them and read back correctly, but nobody has yet
watched the controller do them. Among them are motion controls, macro
recording from the controller, and which stored colour drives which light.
The full list is in
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#still-to-be-checked-with-the-controller-in-hand).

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

## For developers

- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) - running from a folder
  without installing, the tests, and where everything is in the code
- [docs/PROTOCOL.md](docs/PROTOCOL.md) - what is known about the
  controller's protocol, and the safety rules the app follows

## Licence

MIT, see [LICENSE](LICENSE). Not affiliated with or endorsed by GameSir.
"GameSir" and "Cyclone" are trademarks of their owner and are used here
only to say which controller this works with.

See also [gamesir-cyclone2-linux](https://github.com/MiguelSanzBr/gamesir-cyclone2-linux),
a separate project with the same aim.
