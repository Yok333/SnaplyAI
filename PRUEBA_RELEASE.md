# Release smoke test

Short check of a SnaplyAI installer before publishing it. The script
`humo_release.ps1` does the main steps without Python and without windows.
It takes about a minute.

Run it in a **clean Windows account or a virtual machine**. The script
installs SnaplyAI for the current Windows user, writes the Apps entry and
removes everything at the end. If SnaplyAI is already installed or open for
that user, the script stops without touching anything. It has no forced
mode on purpose.

Run the script from the project folder: it reads the version to check from
`instalador.py`, next to it.

## What the script does

1. Installs `SnaplyAI Setup.exe` with `--quiet` (no window).
2. Checks the files in `%LOCALAPPDATA%\Programs\SnaplyAI`, the Start Menu
   and Desktop shortcuts, and the `DisplayVersion` in the Apps entry.
3. Writes a marker in `datos` and updates over the install with
   `--update --dest <folder>`: the marker must stay and the version must
   be right.
4. Waits for the app window opened by the update, closes it, and opens the
   app again from the installed `.exe`.
5. Runs `Uninstall SnaplyAI.exe --uninstall --quiet` and checks that the
   app files, the shortcuts and the Apps entry are gone and that `datos`
   with the marker stays.
6. Installs again and runs `--uninstall --quiet --remove-data`: now the
   whole folder must be gone.

Exit code 0 means all checks passed. A `FAIL:` line tells what failed.

## Run it

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File humo_release.ps1 `
    -Setup "dist\SnaplyAI Setup.exe"
```

Options:

- `-Setup <path>`: installer to test. Required.
- `-Log <path>`: also saves the output to a text file, for example when
  another account runs the script.

## Manual checks after the script

These need a person, a real Instagram account or another computer:

- Install an older release in the clean account, press its **Update**
  button to install the new one, and check that `datos` stays and the
  version at the top of the window changes.
- Open SnaplyAI from the Desktop shortcut and from the Start Menu.
- Add a photo and change the zoom with the mouse wheel over the right
  column; the list and the preview change.
- Press the X: the "Close SnaplyAI" window must show the three buttons.
  "Keep running in the background" hides the window and leaves the
  SnaplyAI icon next to the clock; click the icon to open the window again
  and use its "Exit" item to close it. "Cancel" keeps the window open.
- With the tray icon: "Exit" closes the app and the tray icon goes away.
- Shortcuts: Ctrl+P opens the publish check, Ctrl+O opens the photo
  chooser, Delete removes the selected photo, Ctrl+Z and Ctrl+Y undo and
  redo, and the left and right arrows change photo.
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
