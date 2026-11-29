# Changelog

## 1.2.0
- Film look, on by default: simulated grain, halation, gate weave and density flicker. Grain is only topped up, so an already-grainy scan gets little or none added. Each frame keeps the same grain on both days it appears.
- `--look clean` on `init` or `render` turns it off; switching redraws every banner and keeps progress.
- Removed the red recording dot from the DAY label.
- Stall warnings: `reel.py mark-failed` records a run that couldn't post (signed out, upload failed, unconfirmed). `next` and `status` return a `warning` after two failures on the same day or two days without a new banner.
- States throughout (README, skill, film list, `reel.py --help`) that the project is made for public-domain films or films you have the rights to share.
- Rights check informs once, then defers: the agent works out the film's status itself, states the DMCA risk once if it isn't public domain, and goes ahead if the person chooses to.
- Fallback verification: if X's markup hides the banner URL, the agent reads the DAY label (or the edge code) from a screenshot of the header instead of re-uploading every day.

## 1.1.0
- Pacing is automatic: frames per banner and run length are chosen from the film's aspect ratio and length. The skill no longer asks.
- Share the video from the Downloads folder: `reel.py find` lists videos there.
- Preview shows days 1-2 and the last two days, so leftover credits are easy to spot.
- Tests and CI; tagged releases publish the skill zip.

## 1.0.0
- First version: film-reel banners, daily advance, browser upload.
