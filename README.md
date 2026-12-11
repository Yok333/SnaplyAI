# Snaply

Publish photos to Instagram from Windows, with a white border and your signature.

<p align="center"><img src="logo.png" alt="Snaply" width="320"></p>

<p align="center"><img src="screenshot.png" alt="The Snaply window, with three photos, the white border and the signature" width="820"></p>

<p align="center"><i>The Snaply window: your photos, the preview with the white border
and the signature, the text of the post, and the publish options.</i></p>

Current version: **1.2**. See [CHANGELOG.md](CHANGELOG.md). The app shows its
version at the top of the window, and tells you when a newer one is on GitHub.

## Download and install

1. Open the [latest release](https://github.com/Yok333/snaply/releases/latest).
2. Download **`Snaply-Setup.exe`**.
3. Run it and press **Install**. The app goes in your own folder, with no
   administrator: `C:\Users\YourName\AppData\Local\Programs\Snaply`.
4. Open **Snaply** from the Start menu or from the Desktop.

**`Snaply.exe`**, in the same release, runs the app without installing it.

### Windows says "Windows protected your PC"

The program has no digital signature, so Windows SmartScreen shows a warning the
first time. Press **More info**, then **Run anyway**. SmartScreen shows this for
new programs that few people have downloaded yet.

### What you need

- Windows 10 or Windows 11.
- Your own Instagram account. Snaply logs in as you, like other desktop tools,
  so Instagram can ask you to confirm the login the first time.

## What it does

- Pick one or many photos from your computer, also the HEIC and HEIF photos
  of an iPhone: Snaply turns them into JPG when you add them.
- Make each photo square with a white border, as the Instagram feed shows it.
- Write your name in a corner of every photo, as a signature.
- Write the text of the post, with hashtags. Snaply counts the 2200 characters.
- Publish to your profile or to your stories, one photo after another, with a
  pause between them.
- Save the list and the text, so you can continue later.
- Lightroom Classic plugin, to send the selected photo to Snaply.

Your user and your password go only to Instagram. Snaply saves the session and,
if you tick the box, the password in your computer, in the `datos` folder, with
the Windows encryption. Nothing goes to another server.

## Build it yourself

The app is Python and tkinter. It needs Python 3 and:

```
pip install -r requirements.txt
python publicar_instagram.py
```

To make the `.exe`, use PyInstaller. The steps are in [README.txt](README.txt).

## License

MIT. See [LICENSE](LICENSE). You can use it, change it and sell it, if you keep
the copyright notice.

The full instructions and the steps of the Lightroom plugin are in
[README.txt](README.txt).
