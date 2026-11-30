# Changelog

## 1.3.5
- Use Claude in Chrome for Cowork banner uploads, with Computer Use in Chrome as a fallback when it supports the file picker.
- Pause posting when neither Chrome upload method is available.

## 1.3.4
- Cowork finds the signed-in X/Twitter profile in Chrome and verifies the same account before scheduled uploads.
- Cowork asks once to save the reel in Downloads for daily updates, with a writable folder or downloadable ZIP as a fallback.

## 1.3.3
- Set the plugin display name to Film Reel Banner.

## 1.3.2
- Show only the short tagline in the Claude Cowork plugin description.

## 1.3.1
- The README preview shows two *Steamboat Willie* strips.
- Use X/Twitter consistently across the project.

## 1.3.0
- The strip now follows 35mm still-film proportions: continuous sprocket holes and frame numbers with the title in the outer margins. Timecodes are gone from under the frames.
- Film look on colour films: a gentle print tone and separate grain per colour layer. Black-and-white films keep their tones.
- Removed the timecode from the top-right label, which now reads just `DAY 002 / 007`.
- Less work for the person: the agent picks the browser, keeps the reel next to the film when it came from a shared folder, and copies each banner into the session itself before uploading.
- Upload guide, from the first live test: prefer a browser that can upload files, and wait for the Edit profile dialog to close before leaving the page.
- README image now shows a real reel (*Steamboat Willie*).

## 1.2.0
- Film look, on by default: simulated grain, halation, gate weave and density flicker. Grain is only topped up, so an already-grainy scan gets little or none added. Each frame keeps the same grain on both days it appears.
- `--look clean` on `init` or `render` turns it off; switching redraws every banner and keeps progress.
- Removed the red recording dot from the DAY label.
- Stall warnings: `reel.py mark-failed` records a run that couldn't post (signed out, upload failed, unconfirmed). `next` and `status` return a `warning` after two failures on the same day or two days without a new banner.
- States throughout (README, skill, film list, `reel.py --help`) that the project is made for public-domain films or films you have the rights to share.
- Rights check informs once, then defers: the agent works out the film's status itself, states the DMCA risk once if it isn't public domain, and goes ahead if the person chooses to.
- Fallback verification: if X/Twitter's markup hides the banner URL, the agent reads the DAY label (or the edge code) from a screenshot of the header instead of re-uploading every day.

## 1.1.0
- Pacing is automatic: frames per banner and run length are chosen from the film's aspect ratio and length. The skill no longer asks.
- Share the video from the Downloads folder: `reel.py find` lists videos there.
- Preview shows days 1-2 and the last two days, so leftover credits are easy to spot.
- Tests and CI; tagged releases publish the skill zip.

## 1.0.0
- First version: film-reel banners, daily advance, browser upload.
