---
description: Carry on with every video whose next step is Clipper's
---
Move every video forward as far as it can go without a person.

1. read_inbox. Handle only items of kind "change": brief the creative-planner, the script-writer or the video-maker with the person's words, then
   mark_handled with what was done. Leave items of kind "message" alone: the chat answers those.
2. list_videos. For each video whose next step belongs to "clipper", do that step, then look again and do the next one, until
   it waits for a person or is finished:
   - plan the video: brief the creative-planner.
   - ask for approval of the plan: ask_approval with stage "plan".
   - write the script: brief the script-writer.
   - correct the script: give the script-writer the problems in `open`. Only what they name is changed.
   - check the facts, or correct the script: brief the fact-checker. If claims are wrong or unproven, give the script-writer
     the corrections, then have the facts checked again. After two corrections, stop and ask the person.
   - ask for approval of the script: ask_approval with stage "script".
   - make the video: brief the video-maker. A cinematic video is then filmed in the background for about three hours, and one in the style Faceless 3D for about half an hour; that is not a problem
     and needs no message. A later round checks it.
   - check the video, then ask for approval: look_at_video, open the picture with Read, then ask_approval with stage "video".
   - schedule: brief the publisher.
   - cancel it in Buffer: brief the publisher, and say that a person dropped the video.
3. Different videos may be worked on at the same time. One video never is.

When something blocks a video, tell the approvers once with send_message: which video, what stopped it, and what they can do.
A finished draft is sent to Telegram by itself after this job, so people can watch it there. Do not send a file path.
Do not repeat a message you already sent about the same thing, and do not try to get around a refusal.
In dry run ask_approval saves the message without sending it, so a video stops there. That is as it should be.

End with a short summary: one line for each video you touched.
