# Upload a banner to X/Twitter

Goal: replace the profile header with `<reel>/banners/day-NNNN.jpg`, then prove it changed.

X/Twitter's markup changes often. The selectors below are starting points: if one misses,
find the control by its visible text or aria-label (`find` / `read_page`) rather than
guessing coordinates.

## Pick the browser first

In Cowork, use the person's Chrome browser through Claude in Chrome, and have them
connect it if needed. On other surfaces, choose an available browser tool that can
upload a file. Use the base64 route below only if the selected browser tool cannot
upload the file. Record the browser used for the scheduled prompt.

Open X/Twitter in that browser and click **Profile** in the signed-in account's main
navigation. Read the resulting profile URL from the browser and keep it for
verification and scheduling. If signed out, ask the person to sign in during setup.
Never ask for their handle. On scheduled runs, compare the signed-in profile URL
with the scheduled target before editing, ignoring trailing slashes, query strings,
and handle casing. If signed out, record a `signed-out` failure. If the profile
cannot be confirmed or the account differs, record an `unverified` failure and stop
before uploading.

## 0. Record the current banner (for verification)

On the signed-in profile page run:

```js
document.querySelector('a[href$="/header_photo"] img')?.src
  ?? [...document.images].find(i => i.src.includes('profile_banners'))?.src
  ?? null
```

Banner URLs look like `https://pbs.twimg.com/profile_banners/<user-id>/<timestamp>/1500x500`.
The timestamp changes with every new upload. `null` means there is no banner yet.

## 1. Open Edit profile

Go to `https://x.com/settings/profile`, which opens the Edit profile dialog.
If X/Twitter redirects to a login page, stop. Never type their password. If the person is
there, ask them to sign in themselves in that browser and wait; the sign-in persists
for future runs. On a scheduled run, run `mark-failed --reason signed-out` and stop.

## 2. Put the file on the header input

The dialog has two file inputs (`input[type=file]`, usually `data-testid="fileInput"`):
the **first is the header**, the second the avatar. Confirm before uploading:

```js
[...document.querySelectorAll('[role="dialog"] input[type=file]')].map((el, i) => ({
  i, accept: el.accept,
  near: el.closest('div')?.parentElement?.querySelector('[aria-label]')?.getAttribute('aria-label')
}))
```

Pick the input whose nearby label mentions banner/header. Then use whichever route
the browser supports:

### Route A: native file upload (preferred, costs no context)

If the browser tool can set a file input from a path (Claude in Chrome
`file_upload`, Playwright `setInputFiles`, etc.), upload a copy of the banner that the
session owns. Make the copy first, every time, without asking the person: upload tools
often refuse files elsewhere on disk, even in a folder you can read.

- Reel on this machine → copy the banner into the session's working or outputs folder.
- Reel on a linked computer → stage it into the session (`device_stage_files`).

Upload the copy. If you can't reach the reel at all, request access to its folder (a
prompt they approve). Only if the copy is refused too, use Route B, and ask the person
for help only when both routes fail.

### Route B: base64 injection (browsers that can't upload files)

X/Twitter's Content-Security-Policy blocks fetching the image from any other site, so the bytes
travel through the JavaScript calls. `reel.py b64` re-encodes to ≤110 KB (about 3 chunks).

1. `python3 "<reel>/reel.py" b64 "<reel>" --day N --chunk-index 0` prints `n_chunks` and `chunk`.
2. For each index `i` from 0 to `n_chunks-1`, get that chunk and run in the page:
   ```js
   (window.__reel ??= [])[i] = "<chunk i>"; window.__reel.filter(Boolean).length
   ```
   (Substitute the number for `i`.) Paste each chunk exactly as printed. Don't shorten it.
3. Assemble and attach (set `INPUT_INDEX` from the check above, usually 0):
   ```js
   const b64 = window.__reel.join('');
   const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
   const file = new File([bytes], 'day-NNNN.jpg', { type: 'image/jpeg' });
   const input = document.querySelectorAll('[role="dialog"] input[type=file]')[INPUT_INDEX];
   const dt = new DataTransfer(); dt.items.add(file);
   input.files = dt.files;
   input.dispatchEvent(new Event('change', { bubbles: true }));
   delete window.__reel;
   ({ size: file.size, attached: input.files.length })
   ```
   `size` must equal the `bytes` value `reel.py b64` reported.

## 3. Apply the crop, then save

- An "Edit media" crop dialog opens. Don't zoom or drag: the banner is already 3:1.
  Click **Apply** (`data-testid="applyButton"`).
- Back in Edit profile, check that the header preview shows the film strip (one
  screenshot). Then click **Save** (`data-testid="Profile_Save_Button"`).
- **Wait for the Edit profile dialog to close** before navigating anywhere. Leaving
  early cancels the save and the old banner stays.
- Touch nothing else in the dialog: name, bio, avatar, location and website stay as
  they are.

## 4. Verify

Return to the captured profile URL and read the banner URL again (step 0).

- **The timestamp changed** → posted. Run `mark-posted`.
- **The timestamp is the same** → the upload didn't take. One retry from step 1. If
  it's still the same, run `mark-failed --reason upload-failed`, report what you saw
  (screenshot), and stop.
- **No URL can be read** (`null` right after a save, or the script errors) → X/Twitter has
  changed its markup and this check can't tell either way. Use the fallback below.
  Don't upload again: the banner may well be up already.

### Fallback: read the header itself

Take a screenshot of the profile header, zoomed in on it.

1. **DAY label** (on unless `reel.json` has `"label": false`): it must read
   `DAY <day>` with today's day number from `next`. Today's number → posted: run
   `mark-posted --note "verified by screenshot"`. Yesterday's number → treat it as
   "the timestamp is the same" above.
2. **Frame numbers**, if the label is off: the number printed above the first full
   frame, near its left edge (e.g. `41`), must equal `frames[0]` from `next`.
3. **Still unsure** (header too small to read, or it doesn't match either day): don't
   mark the day posted. Run `mark-failed --reason unverified`. If the person is
   there, ask them to look at their profile; on their yes, run
   `mark-posted --note "confirmed by person"`.

The next run retries an unconfirmed day. Re-uploading the same banner is harmless, and
after repeated failures `next` returns a `warning` so the person hears about it.
