# Setting up Clipper

Run `bash setup.sh` first (see README.md). Clipper is then paused and in dry run until you finish this. Run everything from the Clipper folder. Type passwords and
keys only into the hidden prompt of `scripts/secret.sh`, never into a chat or a file.

## The easy way: the Settings page
Start the dashboard and open http://127.0.0.1:8788/#/settings. Sign-in, keys, limits, Telegram and the studio switches are all
there. Every change asks for your yes in a window on this Mac, so Claude cannot make one itself. The steps below do the same by hand.
```bash
.venv/bin/python dashboard/server.py
```
**Limits.** You can cap what Claude may cost per run, per day and per month, and the number of runs a day. On a subscription these are
what the work would cost on the API, not a bill. With an API key they are real costs, and a monthly limit is required. At a limit Clipper starts
nothing new and tells you in Telegram. Sessions you open yourself with `scripts/clipper.sh` are not counted.

## 1. Claude
Get a token for Clipper with `claude setup-token`, then save it:
```bash
bash scripts/secret.sh claude
```
Then open Clipper once, accept the question about trusting this folder, and type `/exit`. Until you do, Claude gives it no tools:
```bash
bash scripts/clipper.sh
```
Clipper shares the usage limit of the Claude plan you sign in with.

## 2. Telegram
1. In Telegram, write to **@BotFather**, send `/newbot`, and follow the steps. Make a **new** bot: never use one bot for two agents.
2. Save the token:
   ```bash
   bash scripts/secret.sh telegram
   ```
3. Write any message to your new bot, then find your number:
   ```bash
   .venv/bin/python scripts/telegram-listen.py --who
   ```
4. In `clipper.env`, fill in `TELEGRAM_CHAT_ID` (the chat) and `TELEGRAM_APPROVER_IDS` (the people who may approve).
5. Start listening, and leave it running (step 9 makes this permanent):
   ```bash
   .venv/bin/python scripts/telegram-listen.py
   ```

Then write to the bot as you would to a colleague. A small messenger (Haiku 5.5, high effort) answers within seconds from the live
dashboard and the saved files, also while a video is being made. Work you ask for is passed on to Clipper, one request after another,
and each result comes back to the chat. `/status` lists every video, `/new` starts a fresh conversation. `/model` and `/effort` choose
who answers you, for example `/model sonnet` or `/effort low`, and `/model default` goes back. `/studio` switches the video engine, the voice, who posts where and the trend sources. `/groups` pauses
a group or turns it on. `/pause` and `/resume` stop and start everything. Only the people in `TELEGRAM_APPROVER_IDS` get an answer. Replies to you are sent in dry run too. While
Clipper is paused it keeps your messages and answers them when it is on again.

Finished drafts come to the chat by themselves, so you can watch a video before its final version is made. The final video comes
with its Approve button. Turn drafts off in the dashboard under Settings, Controls.

## 3. Notion and Higgsfield
```bash
bash scripts/clipper.sh login notion
```
Choose Clipper's own workspace in the browser. Higgsfield is the same (`login higgsfield`) and needs a paid plan. Both are optional.

Always open Clipper with `bash scripts/clipper.sh`. Opened another way, it would use your normal sign-ins, so the guard
blocks Notion and Higgsfield there.

## 4. Voice (ElevenLabs)
Listen to Bangla and English voices on their site before you choose. Save the key with `bash scripts/secret.sh voice`,
then fill in `CLIPPER_VOICE_BN`, `CLIPPER_VOICE_EN` and the price in `clipper.env`. Paid voice also needs `CLIPPER_MONTHLY_USD`.

Another voice: copy `lib/voices/mac.py`, rename it and fill in its six parts. It then shows up under /studio in Telegram. The
free Mac voice is already there.

## 5. Buffer
Connect your three channels in Buffer, and make an API key that may also write media:
```bash
bash scripts/secret.sh buffer
```

## 5b. Meta Business Suite for Facebook (optional)
Only when you want Facebook to go through Meta instead of Buffer. In Meta for Developers make an app, and get a **Page access token**
with `pages_show_list`, `pages_read_engagement` and `pages_manage_posts`. Put the Page's number in `clipper.env` as `META_PAGE_ID=...`, then:
```bash
bash scripts/secret.sh meta
```
Meta asks for the address of a privacy policy: write and host your own. Choose it in Telegram: /studio, Facebook, Meta Business Suite. Scheduled Reels show in Business Suite, Planner. Meta's API cannot
schedule on Instagram, so Instagram stays with Buffer.

## 5c. YouTube numbers for the trend scout (optional, worth it)
With a free YouTube Data API key the scout sees which short videos really get views. Without it, it uses Google Trends, YouTube's
search suggestions and Hacker News.
```bash
bash scripts/secret.sh youtube
```

## 5d. YouTube without Buffer (optional)
Buffer's Free plan takes only one or two YouTube posts a day. Straight to YouTube there are 100 a day, free. Do this once:
1. Open https://console.cloud.google.com with **the Google account that owns the channel** and make a new project, for example "Clipper".
2. Open https://console.cloud.google.com/apis/library/youtube.googleapis.com and turn on **YouTube Data API v3** for that project.
3. Open https://console.cloud.google.com/auth/overview and press Get started. Give the app a name and your email. As the kind of user,
   choose **Personal** when it is offered: it needs no review and the sign-in does not run out. Otherwise choose **External**, and
   afterwards press **Publish app** on the Audience page. Left on "Testing", the sign-in stops working every 7 days.
4. On the Clients page: Create client, **Desktop app**, Create. Keep that window open: Google shows the secret only this once.
5. Sign in. Paste the client ID and secret only here, never in a chat:
   ```bash
   .venv/bin/python scripts/youtube_signin.py
   ```
6. Try it with a private test video, which you delete right afterwards:
   ```bash
   .venv/bin/python scripts/youtube_signin.py test
   ```
7. Choose it in Telegram: /studio, Youtube, YouTube direct.

Scheduled videos show in YouTube Studio, Content, as Scheduled. Clipper can also change when a waiting
video goes out. `... youtube_signin.py status` says whether the sign-in still works, `... out` ends it.

## 6. Email (optional)
A mailbox of its own. Fill in the four email lines in `clipper.env`, then `bash scripts/secret.sh mailbox`.

## 7. Google Drive (optional, not set up yet)
Google's Drive connector needs an OAuth client made in Google Cloud first. Finished videos are kept in `videos/` until then.

## 8. Decide
Subjects live in **groups**: send /groups in Telegram, or tell Clipper about a new one. `CLIPPER_SUBJECT` is only used when there is no group.

In `clipper.env`: `CLIPPER_SUBJECT`, `CLIPPER_AUDIENCE`, `CLIPPER_MONTHLY_USD` and `CLIPPER_CLIPS_PER_DAY`. The last two are 0,
so nothing paid can run until you change them.

## 9. Test, then start
1. `bash tests/run.sh` checks everything without sending anything.
2. Turn Clipper on in the dashboard, under Settings, Controls (or delete the `PAUSED` file) and run `bash scripts/run-job.sh topics manual`. In dry run the messages land in `out/dry_run`.
3. In the same place, turn Dry run off and Background on. The same by hand: `CLIPPER_DRY_RUN=0`, then
   `bash scripts/schedules.sh on`.
4. For the first post, use a test channel.

## 10. Watch it live
```bash
.venv/bin/python dashboard/server.py
```
Then open http://127.0.0.1:8788. It shows who is working, where every video stands, spending, runs and what needs you. Only
this Mac can open it. It counts jobs, chats and sessions opened with Clipper's own sign-ins.

You can also chat there (**Ask Clipper**, or the Chat page) and choose the models:
- **In a chat**, the button under the message box: Smart picks a model for each message, or choose one yourself.
- **For the team, Telegram and the jobs**, at the bottom of the Team page.

While Clipper is paused the chat can look things up and answer, but not change or start anything. Scripts and videos are
approved only with the buttons in Telegram, never in a chat.

Pause at any time: `touch PAUSED`. Turn everything off: `bash scripts/schedules.sh off`.

## 11. See it from anywhere (optional)
A copy of the dashboard on your own Vercel account, behind a password. It needs Node and `npm i -g vercel`, then `vercel login`.
1. In Vercel, under Storage, make a free **Upstash Redis** store. Put its name in `clipper.env` as `CLIPPER_LIVE_STORE`.
2. Run the setup. It asks for a password and puts the site online:
   ```bash
   bash scripts/live.sh setup
   ```
3. Look up the site's address in Vercel, put it in `clipper.env` as `CLIPPER_LIVE_SITE=https://...`, and start sending:
   ```bash
   bash scripts/live.sh on
   ```
More about it is in `web/README.md`.
