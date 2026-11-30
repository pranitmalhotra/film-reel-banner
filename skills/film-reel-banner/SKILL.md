---
name: film-reel-banner
description: A whole film, one strip a day, in your X/Twitter banner.
license: MIT
compatibility: Needs ffmpeg and Python 3.9+ with Pillow and numpy to build; a browser the agent can drive while signed in to X/Twitter to post.
metadata:
  version: "1.3.5"
---

# Film Reel Banner

A movie becomes a strip of 35mm-style film in the X/Twitter banner (1500x500). Each day the
**reel** advances: today's banner starts on yesterday's last frame, so anyone who
checks the profile daily watches the film go by. It's made for public-domain films, or
films the person has the rights to share; what they post is their responsibility.

Words used throughout:
- **reel** — the folder holding one film's config, frames, banners and progress (`reel.json`, `state.json`, `banners/day-NNNN.jpg`, `reel.py`).
- **window** — the frames fully visible in one banner.
- **advance** — post the next day's banner. The frame shared with yesterday is the **overlap frame**.

`scripts/reel.py` does all deterministic work and prints one JSON object per command.
Trust its output over your own arithmetic about days and frames.

## Decide the mode

Use this skill to set up or advance a daily film reel. One-off banner design,
general video editing, and posting tweets are outside its scope.

- No reel yet, or the person shares a video → **Setup**.
- A scheduled run, or "advance / next frame / update the banner" → **Daily advance**.
- "How far along is it?" → `python3 <reel>/reel.py status <reel>`. Mention its
  `warning` if there is one.

## Setup

**Keep the person's part small.** They share the film; moving files around is your job.
Never ask them to add, copy or stage the reel or a banner: copy what the browser needs
into the session yourself. In Cowork, use Claude in Chrome for X/Twitter. The only
fallback is Computer Use in the person's Chrome browser, if it can operate Chrome
and use the file picker. Never open X/Twitter in Cowork's built-in browser. If neither
option is ready, explain why and ask the person to connect Claude in Chrome or
enable Computer Use if available. Ask them to sign in if needed. Get the profile
URL from the signed-in browser as described in [references/upload-to-x.md](references/upload-to-x.md).
Never ask the person for their X/Twitter handle.

1. **Get the video.** Three ways, take whichever the person uses:
   - attached in the chat (works for small files only);
   - a path they give you;
   - "it's in my Downloads": get access to the Downloads folder, then run
     `python3 scripts/reel.py find ~/Downloads`. It lists videos newest first with
     length and resolution. If several could be it, ask which. Skip anything marked
     `maybe_still_downloading`. In Cowork, when requesting Downloads access here,
     explain that it will also save the reel there for the daily updates. Reuse that
     approval in step 4 if it covers writing.

   Run `reel.py` where the file lives and read it in place; don't copy multi-GB
   files around. The video is only needed until `build` finishes. After that the reel
   folder is self-contained and the person can delete or move the original.
2. **Rights check: inform, then defer.** Work out the film's status yourself from its
   title and year ([references/films.md](references/films.md) lists known
   public-domain picks). Don't quiz the person about it.
   - Public domain → say so in a few words and move on.
   - Not public domain, or unclear → state it once, plainly: the skill is made for
     public-domain films or films they have the rights to share, and daily frames
     from a copyrighted film can draw DMCA takedowns on their X/Twitter account. Then ask once:
     go ahead, or pick another film. If they go ahead, that's their call. Don't
     repeat the warning, ask them to justify it, or push alternatives, and never
     raise it again on daily runs.
3. **Ask one question — trimming** (AskUserQuestion): "Does the file have studio logos
   or end credits?" Options: no, it's a classic or silent film (trim nothing) / yes,
   a modern film (about 1 min at the start, 8 min at the end) / I'll give times.
   Never guess the trim for the person: a silent film's real ending is easy to cut.
4. **Choose where to save, then build.** In Cowork, ask once: "Can I save the reel
   in Downloads so the daily updates can pick it up from there?" Use the folder
   permission prompt for that question if write access is needed. If the person
   already approved saving there and Downloads is writable, proceed directly.
   Save to `~/Downloads/FilmReels/<film-slug>` and use that reel's absolute path
   for the schedule. If they decline or Downloads remains unwritable, skip Downloads
   and use the first available fallback:
   - The video's local parent folder, if already writable. Outside Cowork, start here.
   - A local folder already connected to the task. Save under its `FilmReels/<film-slug>`.
   - The task's output workspace. Save under `FilmReels/<film-slug>` and deliver a
     downloadable ZIP of the complete reel, including `reel.py`, `reel.json`,
     `state.json`, and the banners.

   A video attachment or read access to a file does not grant write access to its
   parent. If writing to a candidate fails for lack of permission, use the next one.
   After the Downloads request, use existing access for any fallback. Tell the person
   where the reel was saved or share its download link.

   Pacing is automatic. **Do not ask about days or frames per banner.**
   `init` reads the picture's aspect ratio (after cropping letterbox bars) and chooses
   frames per banner so each frame stays readable on a phone (scope 3, 16:9 4, 4:3 5),
   then spreads the film at roughly one still per 20 s, capped at 120 days.
   ```bash
   python3 scripts/reel.py init "<video>" "<reel>" --title "<Title>" --skip-start 60 --skip-end 480
   python3 scripts/reel.py build "<reel>"      # analyse → select → extract → render → verify
   ```
   Tell the person `init`'s `summary` line in one sentence. `build` must end with
   `"ok": true` and no `problems`. A feature film takes a few minutes.
   Needs ffmpeg, Python 3.9+, Pillow and numpy; install any that are missing.
5. **Human checkpoint.** Show `<reel>/preview.jpg`: days 1–2 and the last two days.
   Ask for approval before anything goes public. The last days should show the film's
   real ending. Say in one line that the film look (grain, halation, slight frame
   jitter) is simulated by the script, not scanned from real film, and that it can be
   switched off: `python3 scripts/reel.py render "<reel>" --look clean` (redraws every
   banner, keeps progress; `--look film` switches back). Don't call it real 35mm. If they show credits or a logo, `init --force` with a larger
   `--skip-end` (this resets progress). `render --day N --force` redraws one banner.
6. **First advance with the person watching.** Run Daily advance once. Capture the
   signed-in profile URL during upload and use it in the scheduled task.
7. **Schedule it** using [references/scheduling.md](references/scheduling.md) if the
   scheduled task can read the saved reel and persist changes to `state.json` across
   runs. For a reel built in the task's output workspace, verify that access from a
   separate run before enabling auto-posting. If access cannot be verified, deliver
   the complete ZIP with the latest progress and say that daily posting is unscheduled.

## Daily advance

1. `python3 "<reel>/reel.py" next "<reel>"` and branch on `action`:
   - `skip` → already posted today. Report that and stop.
   - `finished` → the film has played. Tell the person; offer a new film. Stop.
   - `post` → continue with `day` and `banner`. If it has a `warning`, the reel is
     stalling: carry on, but put the warning first in your report (step 5).
2. Upload `banner` as the X/Twitter header by following
   [references/upload-to-x.md](references/upload-to-x.md).
3. Verify: the profile's banner image URL changed, or, if X/Twitter's markup hides it, the
   screenshot fallback in the upload reference. Do not mark the day posted on a claim
   of success alone.
4. `python3 "<reel>/reel.py" mark-posted "<reel>" --day <day>`
5. Report one line: `Day 12/90 posted — 00:41:20 into <Title>.`

If the upload fails or can't be confirmed, don't mark the day posted. Run
`python3 "<reel>/reel.py" mark-failed "<reel>" --day <day> --reason <signed-out|upload-failed|unverified>`
and report the reason. The next run retries the same day, so the reel never skips
frames. When `mark-failed` returns a `warning`, open the report with it and say what
the person needs to do (sign in to X/Twitter in that browser, or check the header and confirm).

## Gotchas

- **Never compute the day yourself.** `next` reads `state.json`; `mark-posted` refuses
  out-of-order days. Use `--force` only to repair state the person asked you to fix.
- **Missed days don't skip frames.** The reel advances once per successful post, not
  per calendar day, so continuity survives a laptop that was asleep.
- **Overriding pacing** is for when the person asks (for example "make it 60 days"):
  `init --days N --frames-per-banner K`. `init` refuses more frames than the film can
  supply distinctly (about one per 0.75 s).
- **Huge rips:** build on the machine where the file already is. Analysis decodes only
  keyframes, so a 30 GB rip is fine. If the video has to be uploaded or transferred
  (size limits), send a 720p proxy instead. Banner frames are only ~350 px wide:
  `ffmpeg -i in.mkv -vf scale=-2:720 -an -sn -c:v libx264 -crf 23 -preset veryfast proxy.mp4`
- **Letterbox bars are cropped automatically** (`cropdetect`). If a film has
  intentional black borders, re-run `init --no-crop`.
- **Dark films:** `select` avoids black frames, but night-heavy films still show many
  dark frames. Say so at the checkpoint rather than brightening frames.
- **Keep the strip centred.** X/Twitter crops the banner's top and bottom on some screens and
  the avatar covers the bottom-left. Don't move the strip or the DAY label there.

## Files

- `scripts/reel.py` — all commands; `reel.py <cmd> -h` for flags.
- `references/upload-to-x.md` — browser steps to replace the X/Twitter header, and verification.
- `references/scheduling.md` — setting up the daily run on each surface.
- `references/films.md` — public-domain films that suit the format.
