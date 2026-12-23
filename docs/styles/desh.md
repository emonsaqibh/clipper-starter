# Faceless 3D

True 3D, like a small documentary: smooth white people without a face, in real Bangladeshi clothes, in places everybody here knows. Every scene
is `{desh: {...}}`. You describe who is where, the light and the camera; Blender films it. A film takes about half an hour, a draft a minute or two.
Good for daily life, money, family, health, work, news, history of a family or a village. Serious and warm; the joke is in what happens. There are
no faces, so everything is said with the head, the hands, the distance between people and the camera.

## A scene

```json
{"desh": {
  "place": "yard", "light": "night",
  "people": [{"id": "father", "look": "man", "at": [-0.4, -0.4], "turn": 15, "looks": "letter", "left": "read", "right": "read",
              "keys": [{"t": 0.75, "looks": "mother"}]},
             {"id": "mother", "look": "woman", "at": [0.9, -1.1], "looks": "father", "keys": [{"t": 0.6, "right": "heart"}]}],
  "things": [{"id": "letter", "model": "letter", "held": "father", "hand": "both"}],
  "camera": [{"t": 0, "on": ["father", "mother"], "frame": "wide", "move": "in"}, {"t": 0.4, "on": "father", "frame": "medium", "angle": 30, "move": "left"},
             {"t": 0.7, "on": "mother", "frame": "medium", "angle": -15}]}}
```

- Distances are metres. x goes right, y up, z toward the camera. `at` is [x, z] on the ground or [x, y, z]. Keep people between x -1.6 and 1.6 and z -1 and
  1.2: the picture is tall and narrow, so two people stand 0.9 to 1.6 apart.
- `turn` is in degrees: 0 faces the camera, 90 faces right, -90 left, 180 away.
- Time `t` goes from 0 (start of the scene) to 1 (its end). `keys` change things: a head, a hand and a turn start to move shortly before the key and
  are there at its t. So put the key on the word that says it. `at` moves during the whole time since the key before; to wait first, repeat the old `at`.
- Every person and thing has its own id. Use the same look, clothes, colours and place for the same person in every scene of the video.

## place, light

- place: yard (a tin house with a raised floor and a door, bulb, clay pots, palms; the raised floor begins at z -0.85, the door is at x 0.9: somebody at
  [0.9, -1.1] stands in it), room (a painted room with a barred window, calendar, shelf, fan and bulb; the wall is at z -1.8), tea_stall (counter at z -0.7 to
  -1.3 with jars, stove and kettle; the seller stands behind it at z -1.9, guests in front at z 0 to 1), street (shops with shutters, wires, street lamps;
  pavement from z -2.2), field (a path between rice, a river, palms; people walk on the path, z -0.5 to 1), studio (one colour and nothing else: for ideas,
  comparisons, numbers).
- light: night (blue dusk and warm lamps; the strongest look), evening (low orange sun), day. Choose one for each place and keep it.
- wall, floor: colours, for the room; wall also for the tin of the yard and for the studio, where dark or full colours look best. bright: -1.5 to 1.5.

## people: at most 5

- look and wears: man (panjabi with lungi and cap, or shirt with trousers, or lungi_shirt), old_man (the same with a grey beard), boy (shirt, or panjabi),
  woman (saree, or kameez), girl (kameez, or saree). Without wears it is the first one.
- colours: colour (the panjabi, shirt, saree or kameez), lower (trousers, or the dark part of the lungi), check (the light part of the lungi), border (of the
  saree; the salwar and scarf of the kameez), blouse. cap: true or false. gamcha: true, false or a colour. size: 0.5 to 1.3.
- sits: true (seat 0.45 high) or the height of the seat. Put a stool, bench, chair or bed with the same `at` and turn. Who sits cannot walk.
- They walk by themselves when `at` changes, and turn the way they go. About 1 metre in a second is a normal walk, 0.5 a slow one.
- looks: an id, "id.head", "id.hand", or a point [x, y, z]. A slow turn of the head is the strongest thing they can do. Into the camera: [0, 1.5, 5].
- left, right: what each hand does: side, lap, read (both hands: letter, newspaper, book), hold, give, phone (looks at it), ear, heart, belly, chin, face, head,
  hip, point (at what they look at), wave, up, shrug, work (both hands busy in front). Or the id of a thing or person near enough to touch.
  Point and touch with the hand on that side: right is the person's own right, on the left in the picture.
- talks: 1 while they speak (0 to 1 in keys): head and hands move with it. lean: forward in degrees. head: [turn, tilt down, tilt aside], added to `looks`.

## things: at most 16

- model: letter, newspaper, book, money, coin, phone, cup, kettle, plate, bottle, basket, sack, parcel, pot, lantern, bulb, hand_fan, fan, clock, tv, sign, stool,
  bench, chair, table, bed, door, rickshaw, boat, tree, banana, palm, mosquito. Real sizes; a mosquito is drawn 8 cm long so it can be seen. size makes it
  bigger or smaller, colour changes its colour. A clock, bulb and fan hang: give them [x, y, z].
- on: the id of a table, stool, bed or other thing it stands on; then `at` counts from the middle of its top. held: the id of a person, with hand r, l or both;
  set that hand to read, hold, give, phone, ear or up. lift: metres higher or lower.
- flies: true for what hovers. tilt: [forward, side] in degrees. grow: a number in keys, to make it larger. show: [from, until]: it is there only then.
- What does not exist you build: parts instead of model, 1 to 24 shapes: {shape, at, size, colour, finish: matte|shiny|glow, turn: [x, y, z], round}. Sizes are
  whole widths: box [w, h, d], ball [w, h, d], tube [radius, height], cone [radius below, radius above, height], ring [radius, thickness], stick [thickness] with
  `to`. Few shapes, few colours, and big enough to read.

## camera: 1 to 6 shots

- {t, on, frame, angle, height, move}. on: an id, id.head, id.hand, a point, or a list of ids that must all be in the picture. frame: wide (a whole person and the
  place), medium (from the knees up), close (head and shoulders, or a thing), macro (a hand, a coin). angle: degrees around it, 0 is from the front.
  height: low, eye, high, top. move: in, out, left, right, orbit, up, down, still. A shot is a hard cut.
- Or a free camera: from and to (points), look and look_to (an id or a point).
- lens: wide, normal, long. blur: 0 sharp everywhere, 1 normal, 3 strong. focus: an id, when it is not what the camera is on.

## labels: at most 6

{text, on, t, until, size: big|small, side: up|left|right}: a cream tag with a thin line to a person or thing, like in a documentary. For a name, a number or a year.
Only words that are in the script. The captions are added by the program in this style, at y 1390 to 1600.

## Directing
- The first 3 seconds show something surprising that is already happening: money that falls out of a hand, a man who stands on a table, a door that nobody opens.
- One clear change at a time, on the word that says it: he looks up; her hand goes to her heart; the lamp goes out.
- The main picture never rests for more than about 2.5 seconds: 2 to 4 shots in a scene, and wide, medium and close by turns.
- Show the thing the sentence is about, close and in a hand. Two people close together or far apart tell more than any gesture.
- Never two scenes after each other from the same angle. Do not fill a place with people who do nothing.
- After the draft look at every scene: is a hand in something, does somebody stand in a wall or a table, is a head cut off, is the thing in the hand to be seen?
