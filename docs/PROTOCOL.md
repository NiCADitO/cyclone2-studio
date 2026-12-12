# GameSir Cyclone 2 configuration protocol

Working notes on how the controller is configured over USB. These were
worked out for interoperability (there is no Linux build of the vendor
tool) by studying how the Windows tool, version 1.14.2, talks to the
controller, and are being checked against a real Cyclone 2 as the project
goes. Items are marked **[verified]** once confirmed on hardware; anything
unmarked is still "as the Windows tool does it".

Test unit: Cyclone 2, USB `3537:1053`, firmware 3.3.3, wired. The same
unit through its 2.4G dongle: USB `3537:100b`, dongle firmware 1.1.8 (see
"Through the dongle" below).
Nothing here has been checked on any other firmware; newer versions exist
(GameSir's site offers a controller flash tool labelled 3.52, seen December
2026). `cyclone2/compat.py` lists the versions tried, and the app warns on
any other.

### Through the dongle

- On Linux the dongle first appears as a device whose configuration
  descriptor cannot be read (the kernel logs error -32), drops off, and
  comes back as `054c:09cc` (PS4 mode, no config channel). Powering the
  controller on with X + Home, the manual's way of picking Xbox mode,
  goes through the same sequence and ends in PS4 mode again.
- Holding View + Menu for about 2 seconds makes it re-enumerate as
  `3537:100b` ("Xbox 360 Controller for Windows") with the config channel
  on its second interface.
- The firmware reply then carries both versions (controller 3.3.3, dongle
  1.1.8), and the USB serial is the controller's own.
- All six blocks read the same bytes as over the cable. Reading them takes
  about 2.1 s.
- Writes are acknowledged and read back correctly: a 1-byte write took
  about 65 ms, a 652-byte write (12 packets) about 590 ms. Profile switch
  works. The live-state report arrives after a heartbeat.
- When the controller goes to sleep the dongle drops off the bus and comes back as `3537:0575`, a device without the
  config channel. When the controller wakes, the dongle comes back as
  `3537:100b`, still in Xbox mode. Seen twice in each direction.
- Not looked at: behaviour when the controller goes out of range, and
  whether the mode is remembered after a full power cycle.

Confirmed on that unit so far:

- heartbeat, firmware version, current profile and block reads all answer
  as described, with replies arriving on report `0x10`
- all six blocks read back at the expected lengths (680 / 635) and decode
  to sensible factory defaults; decode -> encode reproduces every byte
- live state arrives on report `0x12` at 1000 reports a second, **but only
  for about 2 seconds after each heartbeat**. With no heartbeat the stream
  is silent, so the app sends one a second only while something is
  showing live inputs
- a write (`03`) is acknowledged with `10 06 00` after about 6 ms, and the
  bytes read back as written. Writes take effect at once; no commit
  command is needed
- profile switch (`07`) is acknowledged the same way and `0B` then reports
  the new profile
- writes made through the app to profile, Shift and lighting blocks
  (names, mappings, turbo, macros, dead zones, curves, hair trigger, stick
  output, motion, lighting frames, active lighting slot) all read back
  correctly, and restoring a backup returned every block to its original
  bytes

Not confirmed yet (needs someone holding the controller): which input bit
is which button, that each setting changes behaviour the way its label
says, which stored LED colour is which physical light, macro recording
(`16`), light preview (`0D`), whether settings survive a power cycle,
and notifications sent when settings are changed with
button shortcuts on the controller.

## 1. Getting the controller into a configurable state

The config channel only exists when the controller enumerates with
GameSir's own vendor ID. In PS4 or Switch mode it is absent.

| Mode (Home LED) | USB ID | Config channel |
|---|---|---|
| XInput (green), wired | `3537:1053` (hall/ADC revision) or `3537:101d` | yes |
| 2.4G dongle, after View + Menu | `3537:100b` (checked) or `3537:102a` (per vendor tool) | yes |
| DS4 (blue), wired or through the dongle | `054c:09cc` | no |
| Switch (red), wired | `057e:2009` | no |

On Linux the controller's automatic platform detection lands on DS4.
Hold **View + Menu for 2 s** while wired to step XInput -> Switch -> DS4;
stop when the Home LED is green. The choice is remembered for later wired
connections. Holding **M** shows the current mode colour. **[verified]**

In XInput mode the device is a composite of:

- interface 0: vendor class `ff/5d/01` - the gamepad itself, driven by `xpad`
- interface 1: HID - keyboard (report 3), consumer (2), mouse (9) and the
  vendor collection used for configuration **[verified from descriptor]**

Vendor collection (usage page `0xFFF0`, usage `0x40`):

| Report ID | Direction | Size | Purpose |
|---|---|---|---|
| `0x0F` | host -> controller (output) | 63 bytes + ID | commands |
| `0x10` | controller -> host (input) | 63 bytes + ID | replies and notifications |
| `0x12` | controller -> host (input) | 63 bytes + ID | live state (inputs, battery, LEDs) |

Every packet is 64 bytes including the report ID, zero padded.

## 2. Commands

Byte 0 is the report ID, byte 1 the command.

| Cmd | Name | Payload (from byte 2) |
|---|---|---|
| `01` | enter profile config | - |
| `02` | exit profile config | `save` (0/1) |
| `03` | write profile bytes | `profile, offHi, offLo, len, data[len]` (len <= 58) |
| `04` | read profile bytes | `profile, offHi, offLo, len` (len <= 58) |
| `05` | read reply | `profile, offHi, offLo, len, data[len]` |
| `06` | ack | byte 2 = 1 means "busy" |
| `07` | switch active profile | `profile` |
| `08` | commit profile to EEPROM | |
| `09` | read firmware version | - |
| `0A` | firmware version reply | ASCII digits at bytes 4-8 (controller) and 12-16 (dongle) |
| `0B` | read current profile | - |
| `0C` | current profile reply | `profile` |
| `0D` | read RGB state / set light preview | `playing (0/1), frame` when setting |
| `0E` | RGB state reply | |
| `0F` | profile changed (unsolicited) | `profile, offHi, offLo, lenHi, lenLo` |
| `10` | refresh (re-read a changed range) | `profile, offHi, offLo, len` |
| `11` | refresh reply | `profile, offHi, offLo, len, data[len]` |
| `16` | macro record on/off | `paddle (1=L4, 2=R4), state` |
| `20` | vibration test | `66 55 left right` |
| `F2` | heartbeat | `0` (1 = test mode) - sent about once a second |
| `F3`/`F4` | read key status / reply | |
| `FD` | calibration state | `state` |
| `17` | "quick update" | `55 88` - **do not send** |
| `FC` | enter firmware-upgrade mode | **do not send** - reboots into the bootloader |

Profile numbers: `1`-`4` are the four on-board configurations, `5` is the
Shift layer, `0x20` is the lighting block, `0x30` signals "active profile
number changed" in notifications.

Reads and writes address a profile as a flat byte array. A full profile is
fetched as consecutive 58-byte reads; the read is complete when
`offset + len` equals the block length. The vendor tool writes only the
span between the first and last changed byte.

Sends are queued one at a time: wait for the matching reply/ack, resend
after 200 ms, give up after about 10 tries.

## 3. Profile block (680 bytes, profiles 1-4 and Shift)

| Offset | Len | Content |
|---|---|---|
| 0 | 32 | profile name, UTF-8, zero padded |
| 32 | 32 | general settings (below) |
| 64 | 16 x 7 | simple buttons, in order: Up, Down, Left, Right, LB, RB, LS click, RS click, A, B, X, Y, Home, View, Menu, Capture |
| 176 | 159 | L4 back paddle |
| 335 | 159 | R4 back paddle |
| 494 | 28 | LT |
| 522 | 28 | RT |
| 550 | 32 | left stick |
| 582 | 32 | right stick |
| 614 | 33 | motion "aim" |
| 647 | 33 | motion "tilt" |

General settings (offset 32): `0-3` motor strength for left grip, right
grip, LT, RT (values 0/25/50/75/100) - `4-8` audio enable, volume, mixer,
mic mute, mic sensitivity - `9` shift enable - `10` shift button -
`11` D-pad diagonal lock - `12` swap A/B X/Y in XInput - `13` swap in
Switch mode - `14` polling-rate step - `15-31` reserved (preserve).

Simple button (7 bytes): `turbo on, turbo speed, map on, map1, map2, map3,
toggle on`. Up to three targets fire together.

Back paddle (159 bytes): the same 7 bytes, then a macro: `flags`
(bit0 enabled, bit1 press-to-trigger, bit2 loop), `loop time hi, lo`,
`step count`, then 30 steps of `key, hold hi, hold lo, delay hi, delay lo`
(the 30th step has no delay bytes). Times are milliseconds, big-endian.

Trigger (28 bytes): `turbo on, turbo speed`, dead zone
`on, start, end, anti start, anti end`, mapping `on, map1, map2, map3`,
`toggle`, hair trigger `status, start, end` (status bit7 = enabled,
bit0/bit1 = mode 1/2), response curve (13 bytes, below).

Stick (32 bytes): `enabled, raw/square`, dead zone (5 bytes as above),
curve (13 bytes), output mapping (12 bytes): `on, flip X, flip Y, axis
ratio, mouse DPI, output (1 left stick, 2 right stick, 3 wheel, 4 mouse),
cross, up, down, left, right, outer` key codes (`outer` fires when the stick
is pushed to its edge).

Motion (33 bytes): `activation behaviour, trigger key, active axes`
(bit0/bit1), then dead zone, curve and output mapping as for a stick.

Response curve (13 bytes): `on, type, curvature`, then five `(input,
output)` points scaled 0-255. The first is `(0,0)` and the last
`(255,255)`; the three in between are the editable handles, stored
relative to the dead-zone window.

### Values the Windows tool allows

Taken from its user interface; these are the ranges this app offers too.

| Setting | Values |
|---|---|
| Turbo | speed 1-30 (shown as presses a second); off = `turbo on` 0 |
| Mapping | `map on` 1 with up to three targets pressed together; "disabled" is the single target 255; "itself" is `map on` 0 with empty targets. Targets offered: the controller's buttons (not Home, L4 or R4), keyboard, mouse, mic mute, Shift layer |
| Toggle | 0/1 ("continuous trigger": press once to hold, again to release) |
| Macro (L4/R4 only) | up to 30 steps; hold 10-10000 ms, wait 0-10000 ms; step keys are controller buttons and stick directions only; flags bit0 on (steps > 0), bit1 start on long press, bit2 loop; `loop time` is the pause before repeating |
| Report rate | `polling rate step` 0 = 250 Hz, 1 = 500 Hz, 2 = 1000 Hz (per profile) |
| Grip motors | 0, 25, 50, 75, 100 (five levels); the trigger motor bytes are not offered for this model |
| Dead zone | start/end and output min/max each 0-100, start below end; always written with `on` 1 |
| Curve type | 0 linear, 1 curved, 2 S-curve (both shaped by `curvature` 0-100, 50 = straight), 3 custom points. Always written with `on` 1 |
| Hair trigger | status 0 = off, `0x81` = adaptive (rapid trigger), `0x82` = fixed positions; range 1-100 |
| Stick range | `raw` 0 = circle, 1 = raw square-cornered range |
| Stick/motion output | target 1 left stick, 2 right stick, 3 direction keys (`cross` 0-100 sets diagonal overlap; `outer` is an extra key held at the stick's edge), 4 mouse (`mouse dpi` 0-100); `axis ratio` 0-100, 50 = even |
| Motion | behaviour 0 off, 1 while the trigger key is held, 2 trigger key toggles, 3 always on; only one of Aim and Tilt may be on. `axes` 2 = turn (yaw), 1 = tilt (roll), 3 = both (Aim only) |
| Lighting | brightness 0-100, speed 0-20, 1-8 keyframes, standby 0 (never), 1, 5, 10 or 20 minutes |

The Shift layer (block 5) has the same layout as a profile. It applies
while a button mapped to "Shift layer" (code 231) is held, and is shared by
all four profiles.

## 4. Lighting block (635 bytes, profile 0x20)

| Offset | Len | Content |
|---|---|---|
| 0 | 1 | active animation slot (0-3) |
| 1 | 5 x 124 | animation slots |
| 621 | 14 | `audio-reactive flag, user effect, profile LED R, G, B, raise-to-wake flag, standby minutes, 7 reserved` |

Animation slot (124 bytes): `keyframes used, effect count, speed (stored
as 20 - speed), brightness (0-100)` then 8 frames x 5 LED zones x RGB.
Zone order inside a stored frame, by the Windows tool's names: lower left,
lower right, upper left, Home, upper right. Its editor draws these as the
left light, the right light, (not shown), the Home button and the profile
lights. **[order matches the factory block: slot 4 holds the tool's
"white Home, blue/red sides" preset in exactly these positions; the
physical positions are not confirmed by eye]**

The controller only ever selects slots 0-3; the fifth slot is stored but
unused. The Windows tool always writes `effect count` as 5 and never
touches `user effect` or `profile LED`.

Command `0D` with arguments `playing (0/1), frame (1-based)` pauses the
animation on one keyframe, or resumes it, so a frame can be seen while its
colours are edited.

## 5. Live state report (ID 0x12)

The report carries the inputs twice, in the same 10-byte layout:

- bytes 0-9: **output** - what is being sent to games, after remapping,
  dead zones and curves
- bytes 53-62: **physical** - what is really pressed and where the sticks
  really sit. Only this copy reports L4, R4 and M. **[verified: at rest
  the output sticks read exactly 128 while the physical ones wander a
  couple of counts either side]**

Layout of each copy: byte 0 flags/ID, bytes 1-4 left X, left Y, right X,
right Y (centre 128), byte 5 low nibble D-pad hat (0 = up, clockwise to 7,
15 = centred) and high nibble X, A, B, Y, byte 6 LB, RB, LT, RT, View,
Menu, LS, RS, byte 7 bit0 Home, bit1 Capture, bit3 L4, bit4 R4, bit5 M
(paddles and M in the physical copy only), bytes 8-9 analogue LT, RT.
Which bit is which button still needs checking with buttons held.

Byte 53 (the physical copy's flags byte) also carries macro recording:
bit0/1 recording in progress, bit4 L4, bit5 R4.

Bytes 35-37: charge state (1 = charging), battery percent, active lighting
slot **[battery and charging verified]**. Bytes 38-52: five RGB triples,
which the Windows tool reads as the LED colours being shown (Home first).
On the test unit byte 37 and all five triples stayed zero even with a
bright animation selected, so the app does not rely on them.

Bytes 10-34 look like a running counter followed by motion-sensor data;
not decoded yet.

## 6. Key codes used in mappings

| Code | Meaning |
|---|---|
| 1-4 | D-pad Up, Down, Left, Right |
| 5-8 | LB, RB, LS click, RS click |
| 9-12 | A, B, X, Y |
| 13-16 | Home, View, Menu, Capture |
| 17-18 | L4, R4 |
| 19-20 | LT, RT |
| 21-28 | left stick up/down/left/right, right stick up/down/left/right |
| 50-199 | keyboard keys (table in `cyclone2/keycodes.py`) |
| 200-206 | mouse: left, middle, right, button 5, button 4, wheel up, wheel down |
| 230 | mute |
| 231 | shift layer |
| 255 | no function |

## 7. Safety rules for this project

1. Take a raw backup of every block before the first write to a
   controller, and keep it.
2. Preserve bytes we do not understand (reserved areas) exactly as read.
3. Never send `FC` (upgrade mode) or `17` (quick update). Firmware
   updating is out of scope.
4. Write the smallest changed span, as the vendor tool does.
