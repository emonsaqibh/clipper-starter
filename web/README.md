# The live site

The dashboard from anywhere, on your own Vercel address. While control is on it does what the dashboard on the Mac does:
the chat, the conversations from Telegram, the switches, limits, keys and the Studio. Two things are different: finished videos play
only on the Mac and in Telegram, and signing in to Claude opens its page on the Mac. Approving a script or a video asks for the password.

    changes:  this Mac (scripts/push_live.py)  ->  api/push  ->  store  ->  api/stream  ->  the page
    orders:   the page  ->  api/order  ->  store  ->  api/orders  ->  this Mac (scripts/live_control.py)  ->  api/say  ->  the page

- A change arrives about two seconds after it happened while somebody has the site open. When nobody had, the Mac notices within 25 seconds.
- The store is a free Upstash Redis one (500,000 commands a month), which you make in Vercel first. Everything of Clipper's starts
  with `clipper:`. The Mac slows down after 6,000 commands a day, so Clipper cannot use it all up.
- The page is the dashboard's own page. `page/live.js` answers its requests; `build.py` changes the few sentences about windows on the Mac.

## Who may do what
- Looking needs the password. Doing also needs control to be on, which only a person at the Mac can allow, in a window macOS shows.
- What asks for a yes in a window on the Mac asks for the password on the site, with the same words. Only for those words does it count.
- An order is signed by the site, works once and for 90 seconds. One the Mac did not take in 45 seconds is thrown away.
- A key is locked in the browser; only this Mac can open it. Vercel and the store never see it.
- Sent: what the dashboard shows, with email addresses taken out, and the conversations while control is on. Turning it off wipes those.

## Use it
Fill in `CLIPPER_LIVE_STORE` and `CLIPPER_LIVE_SITE` in `clipper.env` first (docs/SETUP.md, step 11).

    bash scripts/live.sh setup          # once
    bash scripts/live.sh deploy         # after the dashboard's page or this folder changed
    bash scripts/live.sh control on     # or off
    bash scripts/live.sh status         # on | off | password

## Test it
    .venv/bin/python tests/test_live.py      # needs Node; not part of tests/run.sh
