<img src="assets/icon.png" alt="D2X icon" width="96" align="right">

# D2X: DInput to XInput

Makes a generic DInput gamepad (Bluetooth or USB) look like an Xbox 360 (XInput) controller to Windows, so games that only support XInput accept it. Windows only.

> **Heads up: this project was created with AI (Claude).** It was written for one specific controller, the **8BitDo Ultimate 2 Wireless over Bluetooth (DInput mode)**, and that is the only controller it has been tested with. It should work with any Bluetooth or USB controller that Windows exposes as a generic DInput gamepad, but that is unverified. **Not tested on Windows 11** (developed and tested on Windows 10). Expect rough edges and please report them.

## How it works

The program reads the real controller through SDL (pygame) and feeds a virtual Xbox 360 pad created with the [ViGEmBus](https://github.com/nefarius/ViGEmBus) driver (via [vgamepad](https://github.com/yannbouteiller/vgamepad)). A small window lets you pick the controller and a mapping, create new mappings, and set hide-original-controller, start-with-Windows and minimize-to-tray. Games see a normal XInput controller.

## Install

You need Windows 10 (Windows 11 is untested) and a controller already paired or plugged in.

**Option A: prebuilt EXE.** Download `D2X.exe` from the [Releases page](../../releases) and run it. No Python needed.

**Option B: build it yourself.** Needs Python 3.10 or newer and PowerShell:

```
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\build.ps1
```

Output: `dist\D2X.exe`. To run from source instead: `.\.venv\Scripts\python.exe app.py`.

### The ViGEmBus driver

## Updates

The EXE checks GitHub for a newer release a few seconds after it starts, then at most once a day. When there is one, the window shows **Update** and **Later**. Nothing downloads until you click **Update**. **Check for updates** at the bottom checks right away.

- It asks the GitHub API for the latest release of this repository, with no login or personal data. Only tags of the form `vX.Y.Z` count.
- It downloads `D2X.exe` from this repository's release page only, and uses the file only if its size and SHA-256 match what GitHub lists for the release asset.
- It then renames the running `D2X.exe` to `D2X.exe.old`, puts the new file in its place, restarts, and deletes the old file. Your settings and mappings are not touched.
- A copy run from source (`python app.py`) opens the release page instead of replacing itself.

The virtual pad needs the ViGEmBus driver. The EXE bundles the installer (version 1.17.333, taken from the vgamepad package). If the driver is missing, the window shows an **Install driver** button; it runs the bundled installer and asks for administrator permission once. If the driver is already installed, nothing extra is needed.

ViGEmBus is end-of-life upstream. It still works, but it is no longer updated.

### The HidHide driver (optional)

Only needed for the **Hide the original controller from games** option (see below). The EXE bundles the official HidHide 1.5.230 installer. If you turn the option on and HidHide is missing, the window shows an **Install HidHide** button that runs the bundled installer (administrator permission, and the installer may ask for a restart). The installer is downloaded by `build.ps1` and checked against a pinned SHA-256 when you build.

## Use

1. Connect the controller (Bluetooth pairing or USB). If it is a Bluetooth pad that sleeps, press a button to wake it.
2. Run `D2X.exe` and leave it running while you play.
3. The window shows **Converting: <controller name>** when it is working. Start your game; it should see an Xbox 360 controller.

Window options:

- **Controller:** `Auto` matches the connected controller to the selected mapping by its USB vendor:product ID. Pick a specific controller to override that. **Refresh** rescans.
- **Mapping:** the mapping to use. Buttons: **New mapping...**, **Delete**, **Open folder**.
- **Hide the original controller from games:** see the next section.
- **Send extra buttons as keys:** see "Extra buttons as keyboard keys" below.
- **Start with Windows:** adds a per-user startup entry (no admin needed). It starts hidden in the tray, or minimized if the tray option is off.
- **Minimize to tray:** minimize and the close button hide the window to the system tray. Right-click the tray icon for Show and Exit.

### Hiding the original controller

Without this option, games can see two controllers: the real DInput pad and the virtual Xbox 360 pad. Some games read both and double every input. Tick **Hide the original controller from games** and D2X uses [HidHide](https://github.com/nefarius/HidHide) to hide the real pad from every program except D2X, so games see only the virtual one.

- D2X adds the real pad to HidHide's blacklist while it runs and removes it again when you exit D2X. D2X's own exe is added to HidHide's application whitelist (this entry stays) so it can keep reading the pad.
- If D2X is killed or crashes, the pad stays hidden until you start D2X again (with the option off, it clears the entry) or remove it with the HidHide configuration client.
- Turning the option on also switches HidHide's global "hiding active" flag on if it was off, and puts it back when you exit.
- Hiding was tested only with the 8BitDo Ultimate 2 over Bluetooth. USB pads are matched by their `USB\` and `HID\` device nodes, which is untested.

### Extra buttons as keyboard keys

An Xbox 360 pad cannot carry back paddles or other extra buttons. With **Send extra buttons as keys** ticked, D2X presses a keyboard key for each of them instead, while the normal controls still go through the virtual Xbox pad: **L4 = Ctrl+Shift+F9, R4 = Ctrl+Shift+F10, PL = Ctrl+Shift+F11, PR = Ctrl+Shift+F12**. Bind those key combinations in the game's own keybinding screen, or in an addon that reads them. (F13 to F16 would be less likely to clash with anything, but World of Warcraft: Forever's Keybindings window did not accept them.)

- The option is off by default. It only does something if the selected mapping has bindings for L4, R4, PL or PR (the last four steps of **New mapping...**; skip any you do not have).
- Keys are sent with Windows' SendInput. A game running as administrator ignores keys from a D2X that is not, so run both the same way.
- Each button press sends exactly one key press. D2X does not repeat, combine or time anything.

## Creating a mapping for your controller

Each controller reports its buttons differently, so a mapping tells the program which physical control is which Xbox control. If your controller has no mapping yet:

1. Connect the controller and open the program.
2. Select your controller in the controller dropdown (leave `Auto` if only one is connected).
3. Click **New mapping...** and type a name, for example `Brand Model`.
4. Follow the prompts. Press or move each control when asked: A, B, X, Y, LB, RB, Back, Start, Guide, stick clicks, D-pad, triggers, both sticks, then the extra buttons L4, R4, PL and PR (skip the ones you do not have).
   - For the stick steps, push the stick fully in the direction asked and hold it.
   - If your controller has no such control, or you do not want to map it, click **Skip this control** to move on.
   - **Cancel** abandons the wizard without saving.
5. The mapping is saved and selected. Test it in a game or in Windows' game controller settings.

Notes on triggers: if your pad reports its triggers as an analog axis, you get analog triggers. Some pads, including the 8BitDo Ultimate 2 over Bluetooth, report them as plain buttons, so they are fully on or off. That is a limit of what the pad sends, not something the program can change.

### Mapping files

Mappings are plain JSON files, one per controller, in `%APPDATA%\D2X\mappings` (the **Open folder** button opens it). The files in this repository's [`mappings`](mappings) folder are copied there on first run. Structure:

```
{ "name": "...", "vidpid": "2DC8:6012", "rest": [axis rest values],
  "bindings": { "A": {"type": "button", "index": 0},
                "DUP": {"type": "hat", "index": 0, "value": [0, 1]},
                "LT": {"type": "button", "index": 8},
                "LX": {"type": "axis", "index": 0, "rest": -0.008, "full": 1.0}, ... } }
```

`vidpid` is the controller's USB vendor:product ID, used by `Auto` to pick the right mapping.

## Contributing your mapping

If you made a mapping for a controller and it works, please open a pull request so it ships by default and others do not have to redo it.

1. Fork this repository.
2. Copy your mapping file from `%APPDATA%\D2X\mappings` into the repository's `mappings` folder. Name it after the controller, for example `Brand Model.json`.
3. Check that `vidpid` is set and that `name` matches the file name.
4. Open a pull request. In the description, say which controller it is, how it connects (Bluetooth, USB, 2.4G dongle), which controller mode it was in (for example DInput), your Windows version, and which games you tried. Mention any controls you skipped.

Bug fixes and other improvements are welcome too.

## Tools

`tools\probe.py` prints a controller's raw axes, buttons and hat. `tools\xcheck.py` lists occupied XInput slots (`watch` prints live values). `tools\hhprobe.py` prints the HidHide active flag, whitelist and blacklist (read-only). `app.py --screenshot out.png` saves a picture of the window and exits. Logs are written to `%APPDATA%\D2X\d2x.log`.

## Known limits

- Xbox 360 style pads are hidden from the list: they are already XInput, and the virtual pad itself is one.
- An Xbox 360 pad has 10 buttons plus the D-pad and Guide, so extra buttons (back paddles and similar) cannot be passed on as controller buttons. They can be sent as Ctrl+Shift+F9 to F12 key presses instead (see above).
- On some pads the triggers are reported as plain buttons, so they are fully on or off (see above).
- The real DInput pad stays visible to games next to the virtual one unless you tick **Hide the original controller from games** (needs the HidHide driver).
- Windows 11 is untested.
- Only the 8BitDo Ultimate 2 over Bluetooth has been tested.

## License

[MIT](LICENSE). Bundled components and their licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
