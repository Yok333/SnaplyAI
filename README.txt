SNAPPLY
=======
Publish photos to Instagram.

What it does
------------
A window where you pick photos from your computer, write the text, and
post them to your Instagram account: to the profile or to a story.


How to install
--------------
Download the two programs from the Releases page of the project:
https://github.com/Yok333/snaply/releases

1. Double-click "Snaply-Setup.exe".
2. Keep "Create a shortcut on the Desktop" if you want one there.
3. Press "Install". The app goes in your own folder, with no administrator:
   C:\Users\YourName\AppData\Local\Programs\Snaply
4. Open Snaply from the Desktop or from the Start menu.

To remove it, open Windows Settings, then Apps, then Snaply, then Uninstall.
Windows asks if you also want to delete the saved data.


How to open the app
-------------------
Double-click "Snaply.exe" (or the shortcut that the installer makes).

You do not need to install Python. The first time, Windows can take a few
seconds, because the program unpacks itself.

If Windows shows "Windows protected your PC", press "More info" and then
"Run anyway". The program is not signed, so Windows shows that notice.


First time
----------
1. Type your Instagram username and password, and press "Connect".
   - If the account uses two-step verification, the app asks for the code.
   - If Instagram asks to verify the account, confirm it on your phone and
     press "Connect" again.
2. The session is saved in the "datos" folder, next to the .exe. Next time
the app opens, it connects by itself with that session: you do not type the
password again. If Instagram rejects the old session, the app asks for the
password again.

"Remember username" keeps the name for the next time. "Remember password"
also keeps the password, and the app fills both boxes when it opens. The
password is saved encrypted for your Windows user, in the file
"datos/clave.bin". Another Windows user or another computer cannot read it.
Clear the box and the password is deleted.


Add photos
----------
You have three ways:

1. Press "Add photos" and choose one or more files (JPG, PNG, WEBP, BMP).
2. Drag photos from a folder in Windows and drop them on the photo list or
   on the preview. You can also drop a whole folder.
3. Press "Choose folder" and pick a folder. The app adds all the photos in
   it and starts watching it.

"Watch folder for new photos" turns on by itself when you choose a folder.
The app follows the folder of the photos you add: when you add photos from
another folder, the watched folder changes to that one.

With the box checked, the app looks at the folder every 2 seconds and adds
the new photos by itself. The label next to the button shows the folder.

The app opens JPG, PNG, WEBP and BMP. It does not open HEIC photos (the
format of many iPhones), so it does not add them: if you drop one, the app
says so in "Activity". Export the photo as JPG first, with the phone or with
Lightroom Classic.

"Include subfolders" makes the folder choices go into the subfolders too. It
works for "Choose folder", for a folder you drop, and for the watch. Leave it
off to use only the photos in the first level.

You can remove one photo or several: click a photo, then click more with
Ctrl (or press Shift for a group), and press "Remove photos". A photo you
remove with "Remove photos" or "Remove all" does not come back while the
folder is watched. To add it again, drop it on the list or add it with
"Add photos".

When you click a photo, the preview shows it, so you see the photo before you
remove it. The line under the preview says which photo it is, for example
"Photo 3 of 8 · playa.jpg · 1080 × 1350 px". When you mark more than one, the
preview shows the last one you clicked and the line says how many are marked,
for example "... · 2 marked".


Duplicated photos
-----------------
The app also remembers the content of every posted photo. If you add the same
photo again, also as a copy in another folder or with another name, "Activity"
tells you that it was posted before. This stops a double post by mistake.


Posted photos
-------------
When a post is ready, the app takes the photos out of the list and writes
the post code in the file "datos/publicadas.txt". The code also appears in
"Activity".

With this, the folder watch does not add a posted photo a second time, even
if you close the app and open it again. This stops a double post by mistake.

If you want to post a photo again on purpose, drop it on the list or add it
with "Add photos". The app adds it, and "Activity" tells you that the photo
was posted before.

To forget the list of posted photos, close the app and delete
"datos/publicadas.txt".


Post
----
1. Write the text. The maximum is 2200 characters. You can also paste a text:
   right-click in the box and choose "Paste".
2. Choose how to post:
   - "Carousel: all photos in one post": up to 10 photos go together in
     one profile post. With one photo, it is a normal post. With more than
     10 photos, the app posts the first 10 as a carousel, then the next 10
     as a new carousel, and so on. It waits the "Pause" time between
     carousels. The text is the same for every carousel.
   - "One photo per post": each photo goes alone, with a pause between
     them.
   - "Story: only the first photo".
3. Press "Publish". The app shows the review window first (see below).
4. Look at the review and press "Post".

When the work finishes, the app puts its window in front and shows a message
with the result, for example "The work is finished. 10 of 10 photos posted."
For one post, the message also has the link of the post. This way you know it
is done while you work in another program. The result stays in "Activity".

The app also plays the sound of Windows and shows a Windows notification (a
"toast", at the bottom right of the screen) with the same text. The notification
shows the name and the icon of the app, so it is easy to know where it comes
from. If Windows does
not show the notification, "Activity" tells you, and the sound and the message
come anyway.

If a photo fails, the app does not take it out of the list. It puts "(failed)"
in front of the name, in red, and says how many failed, for example "2 photo(s)
failed. Press «Publish» to try again." Press "Publish" again: the app posts only
the photos that are still in the list, so it tries the failed ones another time.
The marks go away when a new post starts.

While a batch runs, the window says which photo goes and the time that is
left, for example "Photo 4 of 10: playa.jpg · about 35 min left". In a pause it
says the same for the whole batch: "Paused. 4 minute(s) left · batch: about
12 min left". The time counts the pauses that are left and the time the app
took for each photo. During a pause, that time goes down with the countdown,
minute by minute.

Before a long batch (more than one photo with a pause, or more than 10 photos),
the app asks Instagram if the session still works. If the session is closed,
nothing is posted: the photos and the text stay in the window, and a message
tells you to press "Connect" with your user and password and then "Publish"
again. If the internet fails, the app tells you in the same way. "Activity"
keeps a line of what happened.

In a carousel, the first photo of the list is the cover. To change the order,
choose a photo in the list and press "Up" or "Down". The list and the preview
follow the new order.


Posts a day and the daily limit
-------------------------------
The top of the window shows the posts of today, for example "Today: 4 / 20
posts".

"Max posts a day" sets the limit, 20 by default. When the limit is reached,
the app does not post more that day: it says so in "Activity", waits until
the next day, and then goes on by itself with the photos that are still in
the list. Leave the app open for that.

Press "Stop" to cancel the wait. The photos stay in the list.

Instagram blocks accounts that post a lot. 20 posts a day is already a lot:
for a normal account, use 3 to 5.


Delete the last post
--------------------
"Delete last post" deletes from Instagram the last post that the app made,
with the text you sent. The photos go back to the list, so you can correct
the text and post them again.

The button asks first. It works with the session you have, so press
"Connect" before you use it.


Review before posting
---------------------
"Publish" does not send the post. It opens a window with what will go out:

- The first photo, with the white border and the signature, as Instagram
  will show it. The name of the photo is under it.
- The final text, with the hashtags, and the count of characters.
- What will happen: one post, a carousel, the number of carousels, the story,
  or the pause between posts.

Press "Post" to send it. Press "Back" to change something: the app closes the
window and nothing goes out. The same happens if you close the window with X.

When you press "Publish" again, the app shows the review again, with the new
text and the new photos.


Photo hashtags (block 3)
------------------------
"Add photo hashtags" puts a list of 28 hashtags for photography at the end
of your text. They help your photo and your name as a photographer reach
more people. The list is in the app: you do not need an account or internet.

- With a text in the box, check the box and the app adds the hashtags right
  away. You see them and you can change them or take one out.
- With an empty box, the app adds them when you press "Publish".
- Uncheck the box and the app takes out the hashtags that it put in.
- After you publish, the hashtags stay in the text box.
- The hashtags are in English. These photography tags reach people in every
  country. "Text in" is only for the text and for the AI request.
- The app does not repeat a hashtag that your text already has, and the text
  never goes over 30 hashtags or 2200 characters. If the text has no room
  for all of them, the app adds the ones that fit.
- "Activity" says how many hashtags the app added.

To change the list, press "Edit hashtags":

- "Your photographer tag": type your name, for example "ana garcia", and
  press "Add to the list". The app makes the tag "#anagarcia" and puts it at
  the end of the list. It remembers the tag for the next time.
- The big box has the hashtags. You can write one per line, or several
  separated by spaces. Add, change or delete them.
- "Save" keeps the list. "Restore defaults" puts the list of the app back.
  "Cancel" closes the window and keeps the old list.
- "Hashtags in each post": how many of the list go in one post. Each post
  uses the next ones, so two posts do not have the same hashtags. At the end
  of the list it starts again at the top.
- The app uses 30 hashtags at most. If the list is longer, it uses the first
  30.


Text ideas from an AI (block 3)
-------------------------------
The app does not use an AI service by itself and does not keep any key. It
opens the AI you already use, in your browser, with the request ready:

1. Choose the site in "AI": ChatGPT, Claude, Gemini, Grok or Copilot.
2. Choose the language of your post in "Text in": Spanish or English.
3. Press "AI text ideas".

The app copies a request and opens the site. The app remembers these two
choices for the next time.

In the AI chat:

1. Paste the request with Ctrl+V. Some sites put it in the chat by
   themselves; if not, paste it.
2. Add the photo you choose, with the button of the chat or by dragging it.
3. Copy the answer, which has the text and 20 hashtags, and paste it in the
   text box of the app. The hashtags are there, in the answer, so you always
   see them and you can change them.

If you already wrote a text, the request asks the AI to keep the idea. If you
chose a photo in the list, the request gives its name. "Activity" says that
the request is in the clipboard.

"Copy photo", under the preview, puts the photo you choose in the Windows
clipboard. Then click in the AI chat and press Ctrl+V: the photo goes in,
without dragging the file.

The copy replaces what was in the clipboard, text included. So paste the
request first, and copy the photo after that.


Several photos, one by one
--------------------------
Choose "One photo per post" and set the pause, from 1 to 60 minutes. The
app posts each photo as a separate profile post:

1. It uploads the first photo.
2. It waits the pause you chose. The status line shows the time left.
3. It uploads the next one, and so on.

At the end, the app tells you how many photos were posted.

- If one photo fails, the app goes on with the next one and writes it in
  "Activity".
- The "Stop" button stops the batch. The photo already posted stays, and
  the rest are not posted.
- With a short pause, Instagram can block the account. For long batches,
  use 5 minutes or more.
- The post text is the same for all the photos in the batch.
- With one photo there is no pause: it goes to the profile.


White border and signature (block 4)
-------------------------------------
- White border: with the box checked, the app makes the photo square (1:1)
  and fills the empty sides with white. The box is checked by default. If
  you uncheck it, the app crops the center of the photo to the profile size
  (between 4:5 and 1.91:1).
- Signature: check "Signature on every photo" and type the text. Choose the
  corner in "Position": bottom or top, right or left. The signature is white
  with a black edge, so you can read it on the photo.
- Signature size: Small, Normal or Large.
- Signature font: Segoe UI, Arial, Georgia, Times New Roman, Impact,
  Consolas or Cursive.
- Opacity: move the bar from 20% to 100%. With less opacity, the signature
  looks softer.
- The preview shows the border and the signature before you publish.
- The app remembers these options, the font, the size, the opacity and the
  signature text for the next time.
- It also remembers the target, the pause, and the size and position of the
  window. If the saved window is off the screen, the app centers it again.


If the network fails or Instagram asks to wait
----------------------------------------------
The box "Retry if the network fails or Instagram asks to wait" is checked
by default. With it, the app does this by itself:

- If the connection fails: it waits 20 seconds and tries again. Then it
  waits 1 minute, then 2 minutes. That is 3 retries after the first try.
- If Instagram asks to wait: it waits 5 minutes and tries again. Then it
  waits 15 minutes. That is 2 retries after the first try.

In "Activity" you see each try and the time left. The text and the photos
are not lost: if everything fails, press "Publish" again.

The "Stop" button also stops the retry wait.


Lightroom Classic (one click)
-----------------------------
The folder "integracion_lightroom" has an export plugin. When Lightroom
finishes exporting, it opens the app with those photos loaded.

Install it once:

1. Copy the folder "PublicarEnInstagram.lrplugin" to a fixed place, for
   example C:\Users\YourName\Documents. Do not move it later.
2. In Lightroom Classic: File > Plug-in Manager > Add. Choose the file
   "Info.lua" in that folder and press Open. Then press Done.
3. The first time you export, if the plugin does not find the app, it asks
   you to choose "Snaply.exe". It saves the path for next time.

Use it:

1. Select the photos and open File > Export.
2. Format JPEG. Quality 85 or more.
3. At the bottom, in "After Export", choose
   "Publish to Instagram: open the app".
4. Press Export. The app opens with the photos.

If you move the .exe, delete the old path in "ruta_app.txt" (inside the
plugin folder) and the plugin asks for the app again.

The full steps and the fixes are in "INSTALL_LIGHTROOM.txt".


Open the app with photos already chosen
---------------------------------------
From a terminal:

    "Snaply.exe" "C:\photos\one.jpg" "C:\photos\two.jpg"


One copy at a time
------------------
You can open only one copy of the app. If you open a second one, the app
brings the open window to the front, says that it is already open, and closes
the second copy. Two copies would watch the same folder and could post the
same photo twice.

If the open window is in the task bar, it comes back to the screen.

If you use the Lightroom plugin while the app is open, the second copy gives
its photos to the open window. The app adds them to the list and says so in
"Activity".

The rule holds while the app runs. If the app closes or crashes, you can open
it again with no problem.


Notes
-----
- With "Carousel", several photos are posted together as an album. With
  "One photo per post", they are posted apart. Stories get only the first
  photo.
- Photos are fitted to the Instagram size by themselves. With the white
  border checked, the photo is never cut.
- The app uses instagrapi, a library that is not official from Instagram.
  If you post many photos very fast, Instagram can block the account for a
  few minutes. The app tells you when that happens.
- Never share the "datos" folder: it keeps your session and, if you ask for
  it, your saved password.
- You can copy the .exe to another folder or to a USB stick. The "datos"
  folder is created where the .exe is.


My texts
--------
"My texts", at the top right of block 3, keeps the texts that you use many
times:

- "Save text", at the top right of block 3, keeps the text of the box with a
  name you choose, without opening the window. "Save this text", in the
  window, does the same.
- Choose a text in the list and press "Insert": it goes to the box.
- "Delete" removes the text of the list.

If a photo has no text of its own, the app uses the text of the box.


A text for each photo
---------------------
"Text for each photo", at the top right of block 3, opens a window with a
box for every photo in the list. It works with "One photo per post": each
photo goes out with its own text. A photo with an empty box uses the text of
the main box.

The app keeps these texts when you close it, with the photos of the list.


Continue later
--------------
When you close the app, it keeps your work for the next time:

- The text of the box and the photos of the list.
- The text of each photo, if you wrote them.

Open the app again and the text and the photos are there. "Activity" says
"Draft from last time". A photo that is no longer in its folder is not added.

If you close the app while a batch is publishing or waiting for a pause, the
app asks first: "The app is still working... Close the app?" If you say no,
nothing happens. If you say yes, the work stops, the photos that are left stay
in the draft, and the post that was going may stay half done.

To start with an empty window next time, remove the photos, clear the text
and close the app.


Shortcuts
---------
- Ctrl+P: publish.
- Ctrl+O: add photos.
- Ctrl+C: copy the photo you chose, when the photo list has the focus.
- Delete: remove the photos you chose, when the photo list has the focus.


Small screens
-------------
The left column has a bar on the right. Drag it to see the blocks that do not
fit when the window is short, for example on a laptop.


Backup and Restore
------------------
"Backup" saves the folder "datos" in a .zip file that you choose. The file
has your account, the session, the hashtag list, the texts and the history of
posted photos.

"Restore" puts a .zip back in "datos". It replaces what you have now, and it
asks first. Close the app and open it again after a restore.


Activity in a file
------------------
Everything in "Activity" also goes to "datos/actividad.txt", with the date
and the time. When the file is larger than 1 MB, the app moves it to
"actividad.old.txt" and starts a new one. This helps when a post fails and
you want to know why.


On the phone (Android)
----------------------
"Snaply.apk" is the same idea for Android: pick photos, white border,
signature, text, and a share to Instagram for each photo. Instagram does not
let another app publish by itself on Android, so Snaply opens the share window
with the photo and the text, and you press "Publish" in Instagram. Copy the
file to the phone, open it, allow the install and open Snaply. The steps are in
"android/README.txt".


Files
-----
Snaply Setup.exe        The installer. It copies the program to your user
                        folder, makes the shortcuts and removes it.
Snaply.exe              The program, to use it without installing.
README.txt              These instructions.
LICENSE                 The MIT license of the project.
logo.png                The logo of the app, at the top of the window.
icono.ico               The icon of the app, in Windows.
datos/                  Saved user, session, posted photos, hashtags, texts
                        and the activity log. Created when you use it.
Snaply.apk              The app for Android.
android/                The Android project, to build the app again.
integracion_lightroom/  The Lightroom Classic plugin and its steps.
publicar_instagram.py   The source code (not needed to use the app).
iniciar.bat             Opens the source code. Needs Python.
requirements.txt        Libraries for the source code.


License
-------
Snaply is free and open software, under the MIT license. You can read it in
"LICENSE". You can use it, copy it, change it and sell it, also in your own
projects. Keep the copyright notice and the license text.
