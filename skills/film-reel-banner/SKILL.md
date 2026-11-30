---
name: film-reel-banner
description: Plays a whole movie in an X/Twitter profile banner, one strip of film per day. Use when someone wants to turn a video or film into a film-reel header/banner, set up the daily banner schedule, or when a scheduled run asks to advance the reel. Not for one-off banner design, general video editing, or posting tweets.
license: MIT
compatibility: Needs ffmpeg and Python 3.9+ with Pillow and numpy to build; a browser the agent can drive while signed in to X/Twitter to post.
metadata:
  version: "1.3.0"
---

# Film reel banner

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

- No reel yet, or the person shares a video → **Setup**.
- A scheduled run, or "advance / next frame / update the banner" → **Daily advance**.
- "How far along is it?" → `python3 <reel>/reel.py status <reel>`. Mention its
  `warning` if there is one.

## Setup

**Keep the person's part small.** They share the film; moving files around is your job.
Never ask them to add, copy or stage the reel or a banner: copy what the browser needs
into the session yourself. Pick the browser yourself too. Ask only for what they alone
can do (sign in to X/Twitter, connect the browser, approve a permission prompt) and the
questions in these steps.

1. **Get the video.** Three ways, take whichever the person uses:
   - attached in the chat (works for small files only);
   - a path they give you;
   - "it's in my Downloads": get access to the Downloads folder (if your environment
     needs a folder-access request, make it), then run
     `python3 scripts/reel.py find ~/Downloads`. It lists videos newest first with
     length and resolution. If several could be it, ask which. Skip anything marked
     `maybe_still_downloading`.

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
4. **Build.** Pacing is automatic. **Do not ask about days or frames per banner.**
   `init` reads the picture's aspect ratio (after cropping letterbox bars) and chooses
   frames per banner so each frame stays readable on a phone (scope 3, 16:9 4, 4:3 5),
   then spreads the film at roughly one still per 20 s, capped at 120 days.
   ```bash
   python3 scripts/reel.py init "<video>" "<reel>" --title "<Title>" --skip-start 60 --skip-end 480
   python3 scripts/reel.py build "<reel>"      # analyse → select → extract → render → verify
   ```
   Tell the person `init`'s `summary` line in one sentence. `build` must end with
   `"ok": true` and no `problems`. A feature film takes a few minutes. Put the reel on
   their computer, never in a temporary workspace (see **Keep the person's part small**):
   - the film came from a folder you can already write to → `<that folder>/FilmReels/<film-slug>`;
   - otherwise → `~/FilmReels/<film-slug>`, requesting that access once if you need it.
   Needs ffmpeg, Python 3.9+, Pillow and numpy; install any that are missing.
5. **Human checkpoint.** Show `<reel>/preview.jpg`: days 1–2 and the last two days.
   Ask for approval before anything goes public. The last days should show the film's
   real ending. Say in one line that the film look (grain, halation, slight frame
   jitter) is simulated by the script, not scanned from real film, and that it can be
   switched off: `python3 scripts/reel.py render "<reel>" --look clean` (redraws every
   banner, keeps progress; `--look film` switches back). Don't call it real 35mm. If they show credits or a logo, `init --force` with a larger
   `--skip-end` (this resets progress). `render --day N --force` redraws one banner.
6. **First advance with the person watching.** Run Daily advance once. They may need
   to sign in to X/Twitter in the browser.
7. **Schedule it.** Create a daily scheduled task per
   [references/scheduling.md](references/scheduling.md).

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
- **X/Twitter blocks outside fetches.** The page's Content-Security-Policy stops `fetch()` to
  other sites, so an image can't be pulled in by URL. Use a native file-upload tool,
  or the base64 route in the upload reference.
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
