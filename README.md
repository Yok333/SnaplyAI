# SnaplyAI

Publish photos to Instagram from Windows, with a white border and your signature.

<p align="center"><img src="logo.png" alt="SnaplyAI" width="320"></p>

<p align="center"><img src="screenshot.png" alt="The SnaplyAI window, with three photos, the white border and the signature" width="820"></p>

<p align="center"><i>The SnaplyAI window: your photos, the preview with the white border
and the signature, the text of the post, and the publish options.</i></p>

Current version: **2.4**. See [CHANGELOG.md](CHANGELOG.md). The app shows its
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
  photo from the watched folder on each of those days, by itself. If the
  computer was off or asleep at that hour, it posts when the app opens or
  the computer wakes, as long as it is still the same day. If the post
  fails, it tries again later that day.
- One photo, one carousel or one story each day: choose "day(s)" next to
  Pause and the hour. SnaplyAI posts one thing a day from the list.
- Add folder: put every photo of a folder in the list with one click.
- Photo list with thumbnails: each photo shows a small picture next to its
  name. Drag photos from Windows and drop them on the list or on the
  preview to add them, or drop a whole folder.
- The account folds to one line, "Connected as @user", with a "Change
  account" button, when the session is ready.
- The "Publish" button stays at the bottom of the right column, always in
  view, without scrolling.
- Export the finished photos: press "Export JPG…" at the bottom of
  the right column, next to "Publish". First choose the JPG quality
  (50 to 100, 92 at first) and, if you marked photos in the list, tick
  "Only the marked photos" to save just those. Then choose a folder.
  SnaplyAI saves each photo as a JPG with the border, the signature
  and the edit, the same as the post. If a photo with the same name is
  already in the folder, it adds `_1`, `_2` and so on. The app
  remembers the quality for the next time.
- Update from the app: when a newer version is on GitHub, a button "Update to
  X" next to the version downloads and installs it, and opens the new
  version. Before it runs the installer, SnaplyAI checks its SHA256 against
  the hash published in the release.
- If a post fails (no internet or session expired), SnaplyAI shows a Windows
  notification and a red bar in the window, with "Retry failed" and
  "Dismiss".
- The tray, next to the clock: when you close the window, SnaplyAI asks if
  it closes completely or keeps running in the background, with the auto
  post and the folder watch on.
- Creative filters in the preview: a "Filter" list gives the photo a new
  look (B&W, Sepia, Warm, Cool, Vivid, Fade, Drama or Noir). The post
  goes out with the filter, and the border and the signature stay the
  same.
- Edit the photo in the preview: zoom and drag to frame it, light and
  colour bars, effects, straighten, border colour and frame,
  background, your own image as signature and a local retouch (bokeh,
  smooth skin). Undo
  and Redo for the edit, the border, the frame, the signature, the
  styles and "Apply to all".
- Save the list and the text, so you can continue later.
- Automatic backups of the `datos` folder in the folder `copias`:
  one before each update and one every week. It runs in the background,
  skips the local model, the logs and the password file, checks the .zip,
  and the last 3 stay. "Restore" lists them with date and size, saves a
  copy of the current data first, and is safe to undo.
- "Start with Windows (minimized to tray)", so the auto post and the
  weekly backup work even when the window is closed.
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

Under the rotate buttons, **Filter** gives the photo a creative look:
**B&W**, **Sepia**, **Warm**, **Cool**, **Vivid**, **Fade**, **Drama** or
**Noir**. The post goes out with the filter, and the white border and the
signature stay as always. **Reset** puts the photo and the filter back,
and each photo keeps its own filter in the draft.

Press and hold **Before / After**, next to Filter, to see the original
photo, with no filter, bars, effects, straighten or retouch, while
you hold the button. When you let go, the edited photo comes back. It
only changes the preview: the post goes out with the edit.

**Frame it.** Move the **Zoom** bar from 1× to 3× and drag the photo in
the preview to choose the part you want. Double-click the photo, or press
**Fit**, to center it again and take the zoom out.

**The photo stays in view.** The photo of the preview stays fixed at the
top of the right column. The controls, below it in the **EDIT PHOTO**
block, scroll with their own bar: you can move the bars of **Adjust &
effects** and see the photo at the same time. If the window is low, the
photo gets smaller to leave room for the controls.

**Adjust & effects.** Press **Adjust & effects ▸**, under **Save style**,
to open the panel. **Big preview**, next to it, opens the same panel in
a separate window: the photo shows big on the left (up to 900 px wide)
and the bars on the right. Move the bars there and the photo changes at
once; the small preview of the main window stays the same. The window
follows the photo you choose in the list, and **Before / After**, Undo,
Redo, colours, **Apply to all** and the styles work the same. At the
top of the panel there are **Undo**, **Redo**, **Before / After**,
**Reset** and **Apply to all** buttons, so you do not need to go back
to the main window while you edit. Double-click the photo, or press
**100%** under it, to see the real pixels at 100 %; drag the photo to
move around it. Press **Fit**, or double-click the photo again, to see
the whole photo again. Move the mouse wheel over the panel on the right
to see the last effects and the local retouch. Close it with the X: the
photo keeps its changes. The panel has:

- **Straighten**: from -15° to +15°.
- **Perspective**: from -100 to 100. Corrects tilted lines: a
  positive value makes the top wider; a negative value makes the
  bottom wider.
- **Aspect ratio**: Original, 1:1, 4:5, 5:4, 16:9 or 9:16. With a
  border, the frame takes that shape and the background fills the
  empty space; without a border, the photo is cropped to that shape.
  Each photo keeps its own ratio.
- **Auto light**: one press looks at the histogram and moves
  **Brightness** and **Contrast** to stretch the lights and the
  shadows and centre the light.
- **Brightness, Contrast, Highlights, Shadows, Blacks, Saturation,
  Vibrance, Temperature, Tint, Hue, Sharpness, Clarity, Dehaze, Noise
  reduction**: from -100 to 100. 0 leaves the photo as it was.
  **Highlights** lowers or raises the very light zones; **Blacks**
  lifts the blacks (matte look) or deepens them; **Vibrance** raises
  the muted colours and takes care of the skin; **Tint** moves the
  colour between green and magenta; **Hue** turns all the colours
  round the colour wheel; **Clarity** gives force to textures (local
  contrast); **Dehaze** takes away the grey veil of foggy or low-light
  photos (a negative value adds haze); **Noise reduction** (0 to 100)
  softens the grain of dark photos and keeps the edges.
- **Vignette, Grain, Glow, Light leak, Split tone, Tilt-shift,
  Chromatic, Soft focus, Duotone, Dust & scratches, Color pop, Prism,
  VHS**: from 0 to 100. **Light leak**
  puts a light in the top right corner; **Split tone** tints the
  shadows and the lights with the colours of the **Shadows** and
  **Lights** buttons under the list (blue and orange at first);
  **Tilt-shift** blurs the top and the bottom and keeps the centre
  sharp; **Chromatic** separates the red and blue channels at the
  edges; **Soft focus** mixes a blurred bright copy (Orton effect);
  **Duotone** turns the photo into the two colours of the **Dark** and
  **Light** buttons (blue and cream at first); **Dust & scratches**
  adds specks and lines of an old photo; **Color pop** keeps only the
  colour of the **Keep** button (red at first) and turns the rest to
  black and white; **Prism** covers the whole photo with diagonal
  bands of rainbow light; **VHS** adds sweep lines, colour fringes
  and noise, like an old video.
- **Effect colours**: press the colour buttons under the effect bars
  — **Shadows** and **Lights** for Split tone, **Dark** and **Light**
  for Duotone, **Keep** for Color pop, **Colour** for Light leak — and
  choose your own colours with the Windows colour window. Each photo
  keeps its colours, and they go with **Apply to all** and the styles.
- **Local retouch**: **Bokeh** (from 0 to 100) blurs the background
  around the centre and keeps the centre sharp, like a portrait lens.
  **Smooth skin** softens skin tones and keeps the edges. Both work on
  your PC, without internet: they use photo filters, not a neural
  network. Bokeh works best when the subject is in the centre of the
  photo.

Double-click any bar in the panel to send it back to 0.

**Reset** puts the photo back as it was: turn, mirror, straighten,
perspective, filter, zoom, bars, effects, aspect ratio and retouch.

**Undo, Redo, Apply to all and styles.** **Undo** and **Redo**, under the
Zoom bar, go back and forward in the whole look: the edit of each photo,
the border and the frame, the signature, the styles and **Apply to all**.
**Apply to all** copies the look of the photo you see (filter, zoom, bars,
effects and aspect ratio) to every photo in the list in one step; each
photo keeps its own turn, mirror, straighten, perspective and retouch.
One **Undo** after **Apply to all** or after a style brings every photo,
the frame and the signature back.
**Save style** saves the look with a name in `datos/estilos.json`: the
edit (filter, zoom, bars, effects, colours and aspect ratio), the frame
(the white border, its thickness and the Polaroid style), the border
colour, the background and the signature (text or image, position,
size, font and opacity). The **Style** list gives it to another photo:
it changes the edit of the photo and the border and signature
controls, so the frame and the signature are shared by all the photos
in the list. Choose a style in the list and press **Rename** to change
its name, or **Delete** to remove it. Tick **Default for new photos**
to give the style you chose in the list to every photo you add later,
also from the watched folder. Uncheck it to add new photos with no
style. Styles saved by older versions only change the edit; the frame
and the signature stay as they are.

**Keyboard shortcuts.** In the main window and in **Big preview**:
**Ctrl+Z** is Undo, **Ctrl+Y** is Redo, the **Left** and **Right**
arrows show the previous and the next photo of the list, and holding
**B** shows the original photo, like **Before / After**; let go of B to
return. When the cursor is in a text box (the post text, the signature),
the keys type or undo the text as usual, and the arrows on a slider move
the slider.

**Border and signature.** In the BORDER AND SIGNATURE block: **Border
100%, **Polaroid style** (more space below the photo), **Background**
(Border colour, Blurred photo or Photo colour). To use your own image
as signature, tick **Use my own image as signature**, under the
signature text, and press **Upload image…** (PNG, JPG, WebP or BMP).
The image goes in the corner you chose instead of the text, with the
same Position, Size and Opacity.

The captions and the key stay in the `datos` folder, in `datos/ia`. The old
app, CaptionAI, wrote these captions: SnaplyAI has it inside.

## Build it yourself

The app is Python and tkinter. It needs Python 3 and:

```
pip install -r requirements.txt
python publicar_instagram.py
```

To make the `.exe`, use PyInstaller. The steps are in [README.txt](README.txt).

Run the fixed tests with `python pruebas.py`.

## License

MIT. See [LICENSE](LICENSE). You can use it, change it and sell it, if you keep
the copyright notice.

The full instructions and the steps of the Lightroom plugin are in
[README.txt](README.txt).
