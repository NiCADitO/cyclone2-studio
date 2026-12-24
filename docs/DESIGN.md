# What Cyclone 2 Studio should be

The project owner's decisions, on one page. Every change is checked against
it. Only the owner changes a decision, and then this page changes in the
same pull request.

Decided between December 11 and 13, 2026.

## The app

- It does for Linux what GameSir Connect does on Windows, for the
  GameSir Cyclone 2.
- It runs on Linux Mint, and is meant for Ubuntu, Fedora and SteamOS too.
- It is public, under the MIT license, and named Cyclone 2 Studio. It
  contains no GameSir code or artwork.
- It never updates the controller's firmware. Bluetooth is left out.

## Your settings are safe

- Always back up before the first change. No backup, no change.
- Write only what changed, then read it back to confirm.
- Keep the newest 20 automatic backups. Never remove one a person made.
- Warn when the controller has firmware the app was not tried on.

## Installing

- One command or one file. Nobody should have to read a page of text to get
  it working.
- The README stays simple, with pictures of the app.

## The screens

- Simple, clean, and easy to understand without help.
- Overview, Buttons, Sticks, Triggers, Vibration, Motion, Lighting, and
  Backups & settings.
- **Buttons:** a labeled tile for every button around a picture of the
  controller, and a "Reset buttons" button. Bumpers and triggers are easy to
  see. L4 and R4 are dashed shapes on the grips. The small middle button is
  called Share, as in the manual.
- **Menu:** the ☰ button folds it down to icons. Its headings are "Profile
  settings" and "Controller settings".
- **Profiles:** tabs at the top, labeled "Active profile". Choosing one
  switches the controller to it.
- **Smallest window:** wide enough for the Buttons page to keep its picture
  and tiles side by side (1060 pixels).
- **Themes:** the original dark and green look is the default. Five more
  come with it, plus one of your own: dark or light, a tint and a highlight.

## How changes are made

- Anything people will see starts with research and pictures. The owner
  picks, then it gets built. If the result differs from the picture, the
  pull request says so.
- Test it, don't guess. What can't be tested is written down or left for the
  owner to decide.
- Every piece of work has an issue. Every pull request is short, and clear
  to someone who has never seen the project.
- Pull requests show before and after pictures of visible changes. No
  picture shows a half-pulled trigger.
- The owner merges.

## Assumed, not confirmed

- "Simple" means a README under 1,000 words. "Short" means a pull request of
  about 300.
- The menu starts open, and the app remembers how you left it.
- In a window shorter than about 800 pixels, the Buttons page scrolls.
- The very first backup is always kept, on top of the newest 20.
- Stick and trigger calibration is left out.
- Vibration has two motors to set, as in GameSir Connect. The first plan
  said four.

## Still to decide

- Where the report rate belongs
  ([issue 13](https://github.com/NiCADitO/cyclone2-studio/issues/13)). It
  is set per profile, but sits under "Controller settings".
- Whether to add four small things GameSir Connect has: copying a light
  slot, reordering light frames, copying a macro, and a reset on the
  Vibration page.

## Where the app falls short of this page

A line goes away when its fix is merged.

- After a failed backup, the next change is saved without one.
- A few actions can lose a setting, such as choosing another option for a
  paddle that has a macro.
- The install command fails on a fresh Ubuntu desktop, which has no `curl`.
- The README is a little over 1,000 words.
- The Overview page is 75 pixels too tall for the window it opens in.
- On Ubuntu and Fedora's newer window system (Wayland), the window can get
  narrower than 1060 pixels.
- The terminal tool still says CAPTURE for Share.
- Nobody has tried the app on Ubuntu, Fedora or SteamOS yet.
