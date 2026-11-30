<p align="center">
  <a href="https://pranitmalhotra.github.io/film-reel-banner-website/">
    <img src="docs/website-desktop.jpg" alt="Film Reel Banner website showing Steamboat Willie as a film strip in an X/Twitter profile banner" width="800">
  </a>
</p>

<p align="center">
  <a href="https://pranitmalhotra.github.io/film-reel-banner-website/">Website</a>
</p>

# Film Reel Banner

**A whole film, one strip a day, in your X/Twitter banner.**

Pick a film. Every morning your header moves forward a few frames, opening on the
frame where yesterday's left off. A typical copy of *Nosferatu* runs about 70 days.
Anyone who visits your profile daily watches it go by.

## Install

film-reel-banner is an open-source agent skill.

**Claude app (claude.ai / desktop):** download `film-reel-banner.zip` from
[Releases](../../releases) and upload it under Settings → Capabilities → Skills.

**Claude Code and 40+ other agents** via the open skills CLI:

```bash
npx skills add pranitmalhotra/film-reel-banner
```

**Claude Code plugin:**

```
/plugin marketplace add pranitmalhotra/film-reel-banner
/plugin install film-reel-banner@film-reel-banner
```

## Updating

Updates are **pull, not push**, so turn on auto-update once and forget it.

- **Claude Code:** run `/plugin`, open **Marketplaces**, select `film-reel-banner`, then **Enable auto-update**. Or update by hand: `/plugin marketplace update film-reel-banner`. A session that's already running keeps the version it loaded; the next one gets the new version.
- **Cowork:** Customize → Plugins, find the `film-reel-banner` marketplace, then **Check for updates** or turn on **Sync automatically**.
- **`npx skills`:** `npx skills update`.
- **Zip upload:** uploads don't update. Download the new zip from Releases and upload it again, or switch to one of the routes above.

Reels you've already built keep working across updates: the reel folder carries its own copy of `reel.py`.

## Use

Give the agent your video any of three ways: attach it, paste its path, or say it's in
your **Downloads** folder. Then:

> Turn this into a film reel banner for my X/Twitter profile.

The agent looks up the film's rights status and tells you once, asks whether to trim
logos and credits, builds every banner, shows you a preview to approve (days 1–2 and
the last two days), and posts Day 1 with you watching. In Cowork, it asks once to
save under `Downloads/FilmReels` for the daily updates and finds your X/Twitter
profile in Chrome. If Downloads is unavailable, it uses a folder it can already
write to or offers the reel as a ZIP. The daily schedule needs ongoing read and
write access to the reel.

Requirements: `ffmpeg`, Python 3.9+, `pillow` and `numpy` (for the build), and a
browser tool your agent can drive while you're signed in to X/Twitter.

## Run the script yourself

```bash
python3 skills/film-reel-banner/scripts/reel.py find ~/Downloads
python3 skills/film-reel-banner/scripts/reel.py init ~/Downloads/movie.mkv ~/FilmReels/nosferatu --title "Nosferatu"
python3 skills/film-reel-banner/scripts/reel.py build ~/FilmReels/nosferatu
python3 ~/FilmReels/nosferatu/reel.py next ~/FilmReels/nosferatu
```

## Rights

film-reel-banner is built for public-domain films, or films you have the rights to
share. Picks that suit the format are in `skills/film-reel-banner/references/films.md`.

If you choose a film that isn't public domain, the agent says so once (daily frames
from a copyrighted film can draw DMCA takedowns on your account) and then does what
you decide. What you post is your responsibility: this project doesn't supply films
or give legal advice, and the agent's rights lookup is a best guess, not a clearance.

## License

MIT
