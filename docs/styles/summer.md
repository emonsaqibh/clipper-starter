# Summer sky

Every scene is {design: {html, css}}. The general rules for scenes hold too: no scripts, links or outside files, no words in css, only words that are
in the script, var(--secs) is the length of the scene.

Summer sky: hand-painted anime on a summer day. Ivory faces with two dots for eyes, a very blue sky, tall white clouds, fresh green, hard-edged shadows, wind in cloth, hair and grass. Always show depth: sky, clouds, land, people, and grass close to the camera, each moving at its own speed.
Good for nature, weather, travel, villages, animals, hope, journeys.
Colours: ink #1D2430 (7 wide, only people and things; land and clouds have no outline), sky #1767B8 to #A9DAF2, clouds #fff with shadow #A9CBE8, green #8CC34F, #5C9C7C, #2F6B2C, sand #CDB38A, red #E0402F.

The page is one svg, viewBox="0 0 1080 1920", style="position:absolute;inset:0". Put ready people, places and things in it with [[name]]. Move a part with your own class on a <g> around it, never on the part itself, and put its place on another <g> outside that: <g transform="translate(300 900)"><g class="mine">[[cup]]</g></g>.
Draw what is not in the kit yourself, in exactly this style: a flat colour, a darker copy of it as a hard shadow on the lower right, then the ink line around it with round ends. A scene of only ready parts looks empty: add the things this story is about.
Check that nothing floats or is cut off. What is behind must cover x -400 to 1480, so a camera move never shows an edge. A camera is one <g> around the whole world with scale (1 to 1.6) and translate.
The captions are added by the program in this style, at y 1390 to 1600. Keep faces and what matters between y 200 and 1300. Below 1650 only ground.

## Directing
- The first 3 seconds show something surprising that is already happening, not a title and not a person who only stands there.
- One clear change at a time, on the word that says it. Then the next.
- Cause and effect that can be seen: a hand touches it, it moves, somebody reacts. Contact is exact: a hand is on the thing, feet are on the ground.
- The main picture never rests for more than about 2.5 seconds: a new pose, a new face, something comes in, or the camera moves closer.
- Vary the shots: wide, middle, very close on a face or a hand. Two scenes after each other never look the same.
- Never two mouths, faces or bodies of one person at the same moment. A change of mood is a hard cut from one head to the other.

## Effects
A fine painted grain lies over everything by itself. No other effects.

## Ready people
A person is a body and a head, both with 0,0 at the neck, so put them on the same spot, the body first:
<g transform="translate(400 940) scale(1.1)">[[boy-hold]][[boy-happy]]</g>
The feet of a standing person are 404 below the neck and the head ends about 200 above it (hats: 330). Make them big: scale 1 to 1.4 in a wide shot, 2 to 3 for a face. To look to the left put scale(-1 1) on the <g>. The girl is smaller: her neck is 84 lower, so her held-out hand is at 95,143 and her seat at y 242.
- who: grandpa, mother, father, girl, boy. Village people: grandpa in white with a white beard, mother in green, father in blue with a moustache, girl in a yellow dress, boy in a white shirt and a red scarf
- body: [[who-pose]] with stand (arms down); walk (walks on the spot, to the right; move it yourself); sit (sits, seen from the front; the seat is at y 200, the feet at y 335); point (points to the right, the finger at 170,-20); hold (holds something out to the right; put it at 120,75); cheer (both arms up); think (one hand at the chin)
- head: [[who-mood]] with happy, laughing, worried, shocked, sad, doubtful, sleepy. Heads blink and move a little by themselves

## Ready places and things
0,0 is the middle of the foot, unless it says that it is already in its place: then write it without a translate.
- [[room]]: an empty room; the floor starts at y 1206, people stand at y 1300. Hang and place things in it yourself; already in its place
- [[sky]]: a deep blue summer sky with soft rays; already in its place
- [[big-clouds]]: a heap of white clouds on the horizon at y 960; move it slowly; already in its place
- [[small-clouds]]: two small clouds high in the sky; already in its place
- [[birds]]: three white birds at 420 to 600, y 380 to 450; already in its place
- [[fields]]: hills, a river and rice fields from y 900 to 1300; already in its place
- [[boat]]: a boat with a sail on the river; 0,0 is the water, 250 wide
- [[trees]]: round trees in front of the river, from x 30 to 1130, foot at y 1100; already in its place
- [[road]]: a sandy road from y 1270 down, with stones until x 2700: move it left when someone rides; already in its place
- [[rider]]: a young man who rides a bicycle to the right with a parcel, everything moving; 560 wide, 780 high. He stays in place, so move the road and the fields left
- [[grass]]: grass close to the camera, from y 1450 down, until x 2300; already in its place
- [[house]]: a village house with a straw roof, 440 wide, 350 high
- [[table]]: 300 wide, the top is at y -170
- [[chair]]: the seat is at y -132
- [[sofa]]: 540 wide, the seat is at y -130: put a sitting person at y -330
- [[bed]]: 520 wide; a person lies on it with rotate(-90), the pillow is left
- [[door]]: 200 wide, 420 high
- [[tree]]: 300 wide, 450 high, moves in the wind
- [[plant]]: a plant in a pot, 220 high
- [[book]]: an open book, 180 wide
- [[cup]]: a cup with steam, 70 high
- [[clock]]: a round wall clock, 160 wide
- [[phone]]: a phone, 88 wide, 175 high
- [[bulb]]: a shining bulb: an idea
- [[coin]]: a gold coin, 100 wide
- [[box]]: a closed box, 200 wide
- [[window]]: for a wall, 300 wide, 330 high
- [[cloud]]: 330 wide
- [[question]]: a drawn question mark, 180 high
- [[bang]]: a drawn exclamation mark: danger, surprise
- [[sweat]]: drops of sweat that fly off to the upper right, beside a head
