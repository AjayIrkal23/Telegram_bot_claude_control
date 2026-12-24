# Sending and receiving files

Part of [SPEC.md](SPEC.md). Packages P15 (the app) and P16 (the chat). Contracts: [contracts.md](contracts.md) 15, 22, 10.3 (Files), 10.4 (`transfers`), 20.1 and 20.2 (shared from
another app). His words (23 December, 08:23): "Everywhere I want a proper file transfer feature … where I can send the file or receive the file, multiple files".

| From | To | How |
|---|---|---|
| the phone or computer | a PC, any folder | Files › Send, dropping, pasting, the camera, "Share" from another app |
| a PC | the phone or computer | Files › select › Download or Share… |
| the chat | a PC | send files to the bot, it asks once where to |
| a PC | the chat | in the app "Send to chat"; in the chat the page Files, after it was allowed in the app |

## 1. In the app (P15)

**Files tab.** P8 built it with sending and downloading; P15 puts the queue behind both. The button **Send** opens a sheet: [Photos and videos] [Camera] [Files] [A folder] (what the device cannot
do is not there), and the folder that is open is the target. Computer: drop files and folders on the list (the folder under the pointer is marked), or paste. With a selection the bar at the
bottom has [Download] [Share…] [Send to chat] beside copy, move and delete.

**While something runs**, a strip stands above the tab bar on every page of the app: "↑ 3 of 12 · 41 % · 2 min left", a tap opens Transfers.

**Transfers** (`[pc, 'files', 'transfers']`, also from the strip and from the Files tab):

```
Transfers                                            [Pause all] [Clear]
↑ to (M) mercy  ~/Downloads                3 of 12 · 1.2 of 2.9 GB
   film.mp4            ▮▮▮▮▮▮▯▯▯  61 %   8.2 MB/s   [‖] [✕]
   IMG_2041.jpg        waits
   notes.txt           ✕ There is something with that name.  [Keep both] [Replace] [Skip]
Earlier
   report.pdf          ✓ to girni ~/Documents, 09:12          [Show]
   video.mov           ○ stopped at 40 %. Choose it again and it goes on.  [Choose]
   3 photos            ✓ from the chat to mercy, yesterday     [Show]
```

It shows both PCs, both directions and what went through the chat. [Show] opens the folder. A failed one says why in one sentence and has [Try again]; "Try all again" when there are
several. An upload in the background says "Waits for the app".

**Shared from another app** (`view=share`): "Send 4 files (18 MB) to" with the two PCs, then the folder: Downloads, the last three, [Another folder]; it remembers both. [Send]. More than one share
before he answers: they are added. An iPhone has no such entry in its share sheet: "This app › Files › Send", or the chat.

**Room, names, folders**: contracts 22.2. The keep-awake switch stands on the page Transfers: "Keep the screen on while files are on their way".

## 2. In the chat (P16)

One panel, as everywhere in the chat; never a message for each file. His own messages with the files stay where they are.

```
3 files · 14 MB                                    (an album, or what comes within 2 seconds, is one question)
Where to?
They go to the folder From Telegram.
[Save on mercy]     [Save on girni]
[mercy · Downloads] [mercy · RLIPL]                 folders that he has allowed in the app, the last used first
[Another folder…]                                   opens the app's Files
[Cancel]            [↻ Refresh]
```
His first question also says, and later ones do not: "Another folder: open it in the app, tap ⋯, then “Allow the chat to save here”." and "Telegram keeps a copy of what goes
through the chat." A question that he leaves open has a button on the first page: [3 files: where to?].

After the tap "◐ 2 of 3 … IMG_2041.jpg", then "✓ 3 files are on mercy in Downloads/From Telegram." with [Show in the app]. Partly: "✓ 2 files … ✕ film.mp4 is 1.2 GB; the chat takes 20 MB."
[Send it with the app]. Files that come while an older question waits join it. A PC that is off is not offered. After a restart of the bot, or on the other PC, the question is still
good, because Telegram's file ids are kept with the panel.

**Files** on the page of a PC (`fl:<tag>`, beside Face Guard where that is) and on its Status, only when its virtual PC runs:

- not allowed: "Taking files out of mercy through the chat needs your yes in the app, for a short time. Whoever has your Telegram open cannot do it alone." [Allow in the app]
  (`/tg/?pc=mercy&view=chat-files`);
- allowed: "Open until 09:45", the places, then folders and files, 8 a page, a tap opens a folder or marks a file (✓), [Send 3 files (12 MB)], [Up], [Unmark all]. Then one album with the
  files, and the panel says "✓ 3 files sent." and names what was too large with [Get it with the app].

`fakechat.py` learns documents, photos, albums and `sendMediaGroup`. The look follows `DESIGN.md`.

## 3. What keeps it safe

- Nothing that arrives is opened, unpacked or run, and no file gets the right to be run (contracts 22.3).
- No file takes the place of another without his tap; through the chat never.
- Through the chat files go only into "From Telegram" until he has allowed another folder in the app.
- Out through the chat only what he sends from the unlocked app, or while he has allowed it there with PIN or fingerprint, for at most an hour.
- Telegram keeps what goes through the chat. Both ways say so once; the way through the app is encrypted up to the PC and leaves nothing on a server.
- As long as the chat may open Claude projects without a PIN (SPEC.md decision 14), somebody with his Telegram session has a stronger way to the files than this one. These rules hold already, and
  they are complete on the day when that door closes.

## 4. Tests and done-when

- P15, PC side (`test_transfer_*.py`): `transfers` over an upload that is cut and goes on, a cancelled one, a zip of a folder, one of root; the list after a restart; `files.room`.
- P15, web: 30 files with two at once and one that fails; pause, go on, cancel; a cut in the middle goes on at the byte that the PC names; `offline` and back; the page hidden and shown;
  room refused before the first byte; the three answers for names that are there; a dropped folder with three levels; shared files from the database; Share… only where the device can;
  a queue holds the page (`holdPage`) and lets it go at the end.
- P16 (`test_send_ui.py`, driven by button labels; `test_chatfiles.py` against the fake Bot API): `clean_name` with `../x`, `C:\\x\\y.txt`, a name of 300 bytes, control and direction characters, an empty one; an album of ten is one question; 21 MB is not tried; two PCs, one off; a target that is not on
  the list is refused also when the button is forged; `receive` never overwrites, stops at 5 GB left and at 2 GB a day; the token stands in no error, log or answer; after a restart the question works;
  without the yes in the app every `chat_files` answers `until: null`; the yes ends by time, by `lock_all` and by `off`; an `id` from before means nothing; what is over 50 MB is named and not sent; a
  foreign user's file is refused and nothing is fetched.
- Real, on his phone (tests.md 4): photos from the gallery and the camera, "Share" from the gallery and from WhatsApp, 1 GB with the screen locked in between, ten files down, an album through the chat both ways.
