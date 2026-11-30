# Schedule the daily advance

Each run is a fresh session with no memory of setup, so the scheduled prompt must name
everything it needs. Use the absolute path where setup saved the reel, normally
`~/Downloads/FilmReels/<film-slug>` expanded to the person's home directory in
Cowork. Use the profile URL observed in the signed-in browser during setup.

## The prompt (fill in the blanks)

```
Use the film-reel-banner skill to do the daily advance for the reel at <ABSOLUTE REEL PATH>.
Use <browser> to open the signed-in X/Twitter profile and confirm it matches <PROFILE URL> before uploading.
If the browser is signed out of X/Twitter, don't try to sign in. Leave the day unposted and tell me.
If the signed-in profile cannot be confirmed or differs from the target, leave the day unposted and tell me.
If reel.py returns a warning, make it the first line of your report.
```

A scheduled run's report is easy to miss. If the surface can notify the person (a push
notification, or a task status that shows as failed), use it when there's a `warning`:
by then the banner has been stuck for at least two days.

## Timing

- Once a day at a fixed local time. Avoid the top of the hour (scheduled jobs pile up
  there): use e.g. 09:07, not 09:00.
- The reel advances once per successful post, so a missed day just shifts the end date.
  Nothing is skipped and nothing needs catching up.

## Per surface

- **Claude app (claude.ai / desktop) with the computer linked:** create a scheduled task
  that requires the local device, since both the reel folder and the browser live on the
  computer. If the task can be given folder access when it's created, give it the reel
  folder, so no run stops to ask. The Claude desktop app must be open and online at run time. Tell the
  person whether the task's runs need their approval for each action, and that they can
  switch it to automatic approval in the task's settings if their org allows it.
  Use Claude in Chrome or Computer Use in Chrome if it supports the file picker.
  If neither upload method is available to a run, leave the day unposted and report
  that it needs a supported Chrome connection. Never switch to the built-in browser.
- **Claude Code:** use its scheduling feature if present. Otherwise use an OS scheduler
  that runs `claude -p "<prompt>"` with a browser tool configured (cron / launchd / Task
  Scheduler).
- **Other agents:** any scheduler that can start the agent with the prompt above works.
  The reel folder carries its own `reel.py`, so the skill's scripts don't need to be on
  that machine.

## After creating it

Check that the first scheduled run posted: `reel.py status` should show
`last_posted_day` one higher the next day.
