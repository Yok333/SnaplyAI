# Release smoke test

Short check of a LightSeeAI installer before publishing it. The script
`humo_release.ps1` does the main steps without Python and without windows.
It takes about a minute.

Run it in a **clean Windows account or a virtual machine**. The script
installs LightSeeAI for the current Windows user, writes the Apps entry and
removes everything at the end. If LightSeeAI is already installed or open for
that user, the script stops without touching anything. It has no forced
mode on purpose.

Run the script from the project folder: it reads the version to check from
`instalador.py`, next to it.

## What the script does

1. Creates a simulated SnaplyAI install with saved data, settings, a saved
   session, a photo list, saved texts, an old backup, an old shortcut, an old
   Apps entry and an old startup entry. Installs `LightSeeAI-Setup.exe` with
   `--quiet` (no window) and checks that the old app files, shortcuts, Apps
   entry and startup entry are replaced and the old data is still intact.
2. Opens LightSeeAI from the installed `.exe`: the old data must move to the
   new `datos` and `copias` folders intact, the old backup must still be
   readable, and the old folder must be gone. Then it removes this test.
3. Installs `LightSeeAI-Setup.exe` with `--quiet` (no window), checks the
   files in `%LOCALAPPDATA%\Programs\LightSeeAI`, the Start Menu and Desktop
   shortcuts, and the `DisplayVersion` in the Apps entry.
4. Writes a marker in `datos` and updates over the install with
   `--update --dest <folder>`: the marker must stay and the version must be
   right.
5. Waits for the app window opened by the update, closes it, and opens the
   app again from the installed `.exe`.
6. Runs `Uninstall LightSeeAI.exe --uninstall --quiet` and checks that the
   app files, the shortcuts and the Apps entry are gone and that `datos`
   with the marker stays.
7. Installs again and runs `--uninstall --quiet --remove-data`: now the
   whole folder must be gone.

Exit code 0 means all checks passed. A `FAIL:` line tells what failed.

## Run it

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File humo_release.ps1 `
    -Setup "salida\LightSeeAI-Setup.exe"
```

Options:

- `-Setup <path>`: installer to test. Required.
- `-Log <path>`: also saves the output to a text file, for example when
  another account runs the script.

On a tag, GitHub Actions runs this script with the installer it just built,
before it publishes the release. If the script fails, the workflow stops and
there is no release. A manual run in a clean account is still useful before
the tag is pushed.

## Manual checks after the script

These need a person, a real Instagram account or another computer:

- Install an older release in the clean account, press its **Update**
  button to install the new one, and check that `datos` stays and the
  version at the top of the window changes.
- Open LightSeeAI from the Desktop shortcut and from the Start Menu.
- Add a photo and change the zoom with the mouse wheel over the right
  column; the list and the preview change.
- Press the X: the "Close LightSeeAI" window must show the three buttons.
  "Keep running in the background" hides the window and leaves the
  LightSeeAI icon next to the clock; click the icon to open the window again
  and use its "Exit" item to close it. "Cancel" keeps the window open.
- With the tray icon: "Exit" closes the app and the tray icon goes away.
- Shortcuts: Ctrl+P opens the publish check, Ctrl+O opens the photo
  chooser, Delete removes the selected photo, Ctrl+Z and Ctrl+Y undo and
  redo, and the left and right arrows change photo.
- Open "Adjust & effects" with a photo and move the bars: the histogram
  and the line under it (clipped lights or shadows) must follow the photo.
  Colour noise, Noise reduction, Dust & scratches, Sharpness, Texture,
  Focus mask, Clarity, Blacks, Split tone, Tilt-shift and Chromatic must
  change the photo clearly at 60 and 100. For Colour noise, Noise
  reduction and Dust & scratches, the change must grow from 0 to 100.
  Whites must change the light zones clearly in both directions and leave
  the dark zones almost equal.
- In "Adjust & effects", Light leak, Split tone, Duotone and Color pop must
  show their colour buttons under their own bar. Press one and choose a
  new colour; the photo must change.
- With Windows display scaling at 125 % or 150 %, the text and controls
  must look sharp, and the main window and "Big preview" must fit the screen.
- Start with an empty `datos` folder: the first-time setup guide must open
  with four steps. Press "Check everything" and check that the list matches
  what is configured (account, folder, signature, auto post time,
  notifications). Close it; the next start must not open the guide alone.
  Open it again with "Setup guide" at the top of the window.
- Connect an Instagram account and publish a test post or story.
- Restore a backup, and choose a second folder for automatic backups in
  "Restore a backup": the next automatic backup must be copied there too
  (the folder keeps the last 3).
- Force an error or check after a failure that `datos/error.log` has the
  date, the version, the Python version and the trace, and that the app
  shows a short message.
- On another PC, download the release from GitHub: SmartScreen may warn
  about the unsigned installer (see `SIGNING.md`); install, open, close and
  uninstall from Windows Settings > Apps. If you do not tick "Also delete
  the saved data", `datos` must stay in the app folder.
