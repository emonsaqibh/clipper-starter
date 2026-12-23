# Cinematic

True 3D. You describe who is where, the light and the camera; the program films it like a real place. Every scene is `{cinema: {...}}`.
Faceless figures, warm and cold light, shallow focus, a camera that is always slowly moving: a serious documentary look, also when the
words are funny. The joke is in what happens, never in silly faces, because there are none.

## A scene

```json
{"cinema": {
  "place": "room", "light": "night",
  "people": [{"id": "man", "look": "man", "shirt": "#C9A24B", "at": [0.3, 0.2], "sits": true, "looks": "swarm1", "left": "lap", "right": "chin",
              "keys": [{"t": 0.5, "right": "shrug", "looks": [0, 1.4, 4]}]}],
  "things": [{"id": "sofa", "model": "sofa", "at": [0, 0.2]}, {"id": "swarm1", "model": "mosquito", "flies": true, "at": [0.4, 1.7, 0.5], "keys": [{"t": 1, "at": [0.2, 1.6, 0.6]}]}],
  "camera": [{"t": 0, "on": "man", "frame": "wide", "move": "in"}, {"t": 0.5, "on": "man", "frame": "close", "angle": -25, "move": "left"}],
  "labels": [{"text": "৮ জন", "on": "man", "t": 0.5, "until": 0.9, "size": "big"}]}}
```

- Distances are metres. x goes right, y up, z toward the camera. `at` is [x, z] on the floor or [x, y, z]. Rooms are x -2.5 to 2.5 and z -1 to 2.5, with the
  back wall at z -1.5. `turn` is in degrees: 0 faces the camera, 90 faces right, -90 left, 180 the back wall.
- Time `t` goes from 0 (start of the scene) to 1 (its end). `keys` change things over time: each key has t and the new values, and everything moves smoothly
  between them. To hold still and then move, repeat the old value in a key right before the move.
- Every person and thing has its own id. Use the same look, colours and place for the same person in every scene.

## place, light

- place: room (living room with a night window, rug, pictures), office (the same room, tiled and plain), shop (full shelves behind), street (road, pavement,
  houses, a street lamp), studio (nothing but one colour; for ideas, comparisons and things that are not a place).
- light: night (moonlight through the blind and warm lamps; the strongest look), evening (orange sun), day. Choose one for each place and keep it.
- wall, floor, curtain: colours like #5C7F82, when the usual ones do not fit. In the studio wall is the colour of everything: dark or full colours look best.
- spot: {on: id}: a beam of light from above on one person or thing. Strong for a verdict, a stage or a question.

## people: at most 8

- look: man, woman, woman_scarf, boy, girl, old_man (bald, white beard, glasses). shirt, trousers, scarf: colours. skirt: true for a long dress. skin: light, medium, brown, dark.
- sits: true on a chair or sofa (put both at the same x, the person's z about the same as the seat's). Without it they stand. They walk by themselves when `at` changes; turn them
  the way they walk.
- looks: an id, "id.head", "id.hand", or a point [x, y, z]. This is how people act without a face: a slow turn of the head says everything. Let someone look into the camera
  ([x, 1.5, 4]) on the strongest line.
- left, right: what each hand does: lap, side, up, wave, shrug, chest, phone, ear, point, chin, face, hold, give, hip, cheer, head, belly, type.
- talks: 1 while they speak (0 to 1 in keys). lean: forward in degrees. head: [turn, down, tilt] in degrees, added to `looks`.

## things: at most 16

- model: sofa, chair, table, low_table, counter, lamp, pendant, plant, tree, phone, laptop, tv, sign, mosquito (at most 10), cup, plate, sack, note, coin, parcel, books, bottle, bed, door, clock,
  bus, heart, brain. All are in real size; a mosquito is drawn 8 cm long so it can be seen. size makes any of them bigger or smaller, colour changes the main colour.
- on: the id of a table, counter or sofa it stands on; then `at` counts from the middle of its top. held: the id of a person, with hand r or l; set that person's hand to phone, hold or give.
- flies: true for mosquitoes and birds: they hover and turn the way they fly. Give each its own path; a swarm is 6 to 10 of them around one point.
- screens for phone, laptop, tv, sign: [{t, lines: ["text", {text, size: big|small, box: "#1F8F5F", colour}], back: "#0E1624"}]. One to three short lines; a new t shows the next screen.
- tilt: [forward, side] in degrees. grow: a number in keys, to make it larger. show: [from, until]: it pops up at that time.
- What does not exist you build: parts instead of model, from 1 to 24 shapes, the first one the biggest. {shape, at, size, colour, finish: matte|shiny|glow, turn: [x, y, z], round, join, cut: true}.
  Sizes are whole widths: box [w, h, d], ball [w, h, d], tube [radius, height], cone [radius below, radius above, height], ring [radius, thickness], stick [thickness] with `to`.
  join: 0.03 melts a part softly into the ones before it; cut takes it away from them. Build with round edges and few colours. A stocking, a trophy, a speech bubble, a crown and a microphone
  are each 3 to 8 parts.

## camera: 1 to 6 shots

- {t, on, frame, angle, height, move}: on = an id or a list of ids, frame = wide (whole body), medium (to the waist), close (the head), macro (very near). The program finds the
  distance, so nothing is cut off.
- angle: how far to the side, in degrees: 0 is from the front of who is filmed. Use -35 to 35 for people, more only to show what they look at.
- height: low (makes someone big), eye, high (makes them small), top. move: in, out, left, right, orbit, up, down, still. lens: wide, normal, long.
- focus: another id, to put something in the front out of focus. blur: 0 to 2.
- Or an exact one: {t, from: [x, y, z], to: [x, y, z], look: id or point, look_to}.

## labels

{text, on: id, t, until, size: big|small, below: true, side: pixels}: words beside a thing, with a thin line to it. This is the clear way to show a number or a name: words on a
screen in the scene are small and part of the world. At most two at the same time.

## How to make it good

- Start in the middle of something happening. The first shot moves and shows the strange or funny thing at once.
- Cut or move every 2 to 3 seconds: wide to show where, medium for what people do, close for what they feel, macro for the detail. Never the same frame twice in a row.
- Keep the actors few: two or three people, 3 to 8 things, and one clear thing to look at in every shot. Use depth: something near, someone in the middle, the room behind.
- Every sentence needs something to happen: someone turns, stands up, walks in, picks up, a light goes on, a thing falls or grows.
- Colours carry the story: one bright shirt for the person it is about, quiet colours for the others.
- An idea without a place (a comparison, a cause, a question) goes to the studio with two or three things and a spot.
- The captions are added by the program at y 1410 to 1610. The camera keeps the subject above them.
- The scenes have the words of the script and no others: every word in labels and screens must be in the script.

Drafts are small, grainy and jerky (6 pictures a second). That is only the draft: judge who is where, what is in the picture and when it happens. In the
twelve moments of look_at_video check that nobody stands inside a thing, that hands and held things are right, and that every shot shows what is said.
