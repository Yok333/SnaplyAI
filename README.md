# SnaplyAI

Publish photos to Instagram from Windows, with a white border and your signature.

<p align="center"><img src="logo.png" alt="SnaplyAI" width="320"></p>

<p align="center"><img src="screenshot.png" alt="The SnaplyAI window, with three photos, the white border and the signature" width="820"></p>

<p align="center"><i>The SnaplyAI window: your photos, the preview with the white border
and the signature, the text of the post, and the publish options.</i></p>

Current version: **2.3**. See [CHANGELOG.md](CHANGELOG.md). The app shows its
version at the top of the window, and tells you when a newer one is on GitHub.

## Download and install

1. Open the [latest release](https://github.com/Yok333/SnaplyAI/releases/latest).
2. Download **`SnaplyAI-Setup.exe`**.
3. Run it and press **Install**. The app goes in your own folder, with no
   administrator: `C:\Users\YourName\AppData\Local\Programs\SnaplyAI`.
4. Open **SnaplyAI** from the Start menu or from the Desktop.

**`SnaplyAI.exe`**, in the same release, runs the app without installing it.

### Windows says "Windows protected your PC"

The program has no digital signature, so Windows SmartScreen shows a warning the
first time. Press **More info**, then **Run anyway**. SmartScreen shows this for
new programs that few people have downloaded yet.

### What you need

- Windows 10 or Windows 11.
- Your own Instagram account. SnaplyAI logs in as you, like other desktop tools,
  so Instagram can ask you to confirm the login the first time.

## What it does

- Pick one or many photos from your computer, also the HEIC and HEIF photos
  of an iPhone: SnaplyAI turns them into JPG when you add them.
- Make each photo square with a white border, as the Instagram feed shows it.
- Write your name in a corner of every photo, as a signature.
- Write the text of the post, with hashtags. SnaplyAI counts the 2200 characters.
- Write the caption with AI: SnaplyAI reads the photo and gives you captions
  and hashtags, with a small offline model, with the measured demo engine or
  with any OpenAI-compatible API. Press the caption and it goes to the text box.
- Publish to your profile or to your stories, one photo after another, with a
  pause between them.
- Auto post: tick the days of the week and an hour, and SnaplyAI posts one
  photo from the watched folder on each of those days, by itself.
- One photo, one carousel or one story each day: choose "day(s)" next to
  Pause and the hour. SnaplyAI posts one thing a day from the list.
- Add folder: put every photo of a folder in the list with one click.
- Update from the app: when a newer version is on GitHub, a button "Update to
  X" next to the version downloads and installs it, and opens the new
  version.
- If a post fails (no internet or session expired), SnaplyAI shows a Windows
  notification and a red bar in the window, with "Retry failed" and
  "Dismiss".
- The tray, next to the clock: when you close the window, SnaplyAI asks if
  it closes completely or keeps running in the background, with the auto
  post and the folder watch on.
- Save the list and the text, so you can continue later.
- Lightroom Classic plugin, to send the selected photo to SnaplyAI.

Your user and your password go only to Instagram. SnaplyAI saves the session and,
if you tick the box, the password in your computer, in the `datos` folder, with
the Windows encryption. Nothing goes to another server.

## AI captions

Press **AI caption options**, at the top right of the post text, and choose the
photo in the list. The window writes captions and hashtags for that photo:

- **Local AI** runs a small vision model on your PC. No key, and no photo
  leaves the computer. The model is 332 MB and you download it once.
- **Demo** reads the light, the colour and the data of the photo.
- **API** uses any OpenAI-compatible address with your key.

**Many photos at once.** Tick **AI text for each photo**, in the post text
block, and press **Write all with AI**. SnaplyAI writes a text for each photo
in the list, with the progress in the activity line, and **Stop AI text**
stops it. Use **One photo per post** to publish each photo with its own
text. **Text for each photo** shows the texts and lets you change them.

Turn a photo with **Left**, **Right**, **Flip** or **Reset**, under the
preview. The app posts the photo turned, and the border and the signature
follow it.

The captions and the key stay in the `datos` folder, in `datos/ia`. The old
app, CaptionAI, wrote these captions: SnaplyAI has it inside.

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
