# Changelog

What changed in each version of SnaplyAI. The app shows its version at the top
of the window.

## 2.3 — 2026-12-21

- New "Auto post" in the PUBLISH block: tick the days of the week and an
  hour. On each of those days the app posts one photo from the watched
  folder, with the text, the border, the signature and the hashtags of the
  panel. It posts at most one photo per day and never twice on the same
  day.
- Open window comes back: opening SnaplyAI again brings the open window to
  the front, also when it is minimized or in the tray. No more "already
  open" message.
- The tray does not hide the window if its icon cannot be added.
- The window size and position are saved only when they are real; a hidden
  or minimized window no longer saves 1x1.
- Failure notice: when a post of a batch or the auto post does not go out (no
  internet, session expired), SnaplyAI shows a Windows notification and a red
  bar in the window, with the reason, "Retry failed" and "Dismiss". The
  failed auto post stays marked when you open the app again.
- Update from the app: when GitHub has a newer version, an "Update to X"
  button next to the version downloads the installer, shows the progress,
  installs the new version and opens it again. The installer accepts
  "--update" to do this without a window.
- Pause in "day(s)": one photo per post each day, one carousel each day, or
  one story each day, at the hour you choose. The rest waits for the next
  day. Works with the photos of the list.
- New "Add folder" button, next to "Add photos": it puts every photo of a
  folder in the list.
- The tray, next to the clock: when you press the X, the app asks if it
  closes completely or keeps running in the background, with the auto post
  and the folder watch. Click the tray icon to open the window again, or
  right-click it to exit. The box "Minimize to the tray", under the top
  buttons, sends the app to the tray when you minimize the window.

## 2.2 — 2026-12-12

- The local AI works again in the version from GitHub: `llama-server.exe` was
  missing from the package, so the window said "the server is not in this
  copy". It is in the package now.
- The download and the new-version notice point to this repository.
- New screenshot of the window, with the GPS box and the signature in Small.

## 2.1 — 2026-12-12

- New icon: the camera and the paper plane on a rounded square. The shortcut
  on the desktop and the taskbar show it.
- The signature size starts at Small every time. You can choose Normal or
  Large after that.
- New option "Add camera + EXIF", in the post text block: it writes the
  camera, the lens, the settings and the date of the photo at the end of the
  text, and it follows the photo you choose. Each post gets the data of its
  own photo. Photos in HEIC keep their data in the JPG that the app makes.
- New box "Add GPS", next to it and off by default: it adds the coordinates
  of the photo to the camera line.
- With "AI text for each photo" on, the post text box shows the text of the
  photo you choose in the list, and what you write goes to that photo.
- With that option on, the app writes the text and the hashtags of each new
  photo by itself, in the background, when you add it.

## 2.0 — 2026-12-12

- The button "AI caption" is now "AI caption options".
- The app starts with 1 caption. You choose if you want more, up to 5.
- The local AI is much faster: one answer with all the captions, and a
  smaller copy of the photo. One photo takes a few seconds, not half a
  minute.
- English is the language of the app. Spanish and Swedish are extras. The
  local model writes in English and Spanish, so Swedish uses the API or
  Demo.
- The options of the AI are inside SnaplyAI, in the post text block: the
  engine, the language, the tone, the captions and the hashtags. The old
  button "AI text ideas" and the ChatGPT, Claude, Gemini, Grok and Copilot
  list are out of the app.
- Under the preview, four buttons turn the photo: "Left", "Right", the
  mirror with "Flip", and "Reset". The post and the preview follow them, and
  the draft keeps them.
- "Copy photo" is out of the app, with its Ctrl+C shortcut.
- CaptionAI is now inside SnaplyAI. One program does the photos and the text.

- New option inside the post text block: "AI text for each photo", with
  "Write all with AI". It writes one text for each photo in the list, one
  after another, shows the progress and stops when you press "Stop AI text".
- New button "AI caption", at the top right of the post text. It writes the
  captions and the hashtags of the photo you choose, and one press puts them in
  the text box.
- Three engines: a small vision model on your PC with no key and no network,
  the measured demo engine, and any OpenAI-compatible API. "Test the API"
  checks the key, the address and the model.
- The language (English, Spanish, Swedish), the tone, the number of captions
  and the number of hashtags are yours to choose. The window remembers them.
- The captions and the key stay in "datos/ia", so the "Backup" takes them. The
  local model stays in your Windows profile and SnaplyAI reuses the one that
  CaptionAI downloaded before.
- The app is called SnaplyAI, with the new logo of a camera and a paper
  plane, and the icon in the taskbar follows the same art.
- The small windows show the icon of the app in the title bar.
- When Instagram does not answer, the app says "No connection to Instagram"
  instead of the technical error of the library.
- If the engine stops in the middle of a photo, the app uses the local AI or
  Demo and says why.

## 1.2 — 2026-12-11

- The colours of the iPhone photos arrive right. The app kept the Display P3
numbers and lost the colour profile on the way to Instagram: the photo came
out dull. Now it turns the colours into sRGB, so they look the same in every
program and on Instagram, and the preview shows what you will post.
- The folder of the converted photos no longer grows. The app deletes the JPG
it made for a HEIC when you remove the photo from the list or when you post
it. Your HEIC file stays where it is.

## 1.1 — 2026-12-11

- Photos in HEIC and HEIF, as an iPhone saves them. The app used to reject
them. Now it turns them into JPG when you add them, the right way up, with
the full size and no visible loss.

## 1.0 — 2026-12-11

First public version.

- Pick one or many photos, and see the list with their names.
- White border: the photo goes in the middle of a white square, as the feed
  shows it. Turn the border off and the photo goes as it is.
- Signature in a corner of every photo, with the size, the font and the
  opacity you choose.
- Text of the post, with a counter of 2200 characters, hashtags and text for
  each photo.
- Publish to the profile (one photo per post, or all in a carousel) or to the
  stories.
- Pause between posts, retry when the network fails, and a limit of posts a
  day.
- The list, the text and the settings are saved. The posted photos are marked
  so you do not post them twice.
- Lightroom Classic plugin, to send the selected photo to SnaplyAI.
- Installer for Windows, with a shortcut and an uninstaller.
- The window is in English. The source code is free, under the MIT license.
