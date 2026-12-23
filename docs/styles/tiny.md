# Tiny world

Every scene is {design: {html, css}}. The general rules for scenes hold too: no scripts, links or outside files, no words in css, only words that are
in the script, var(--secs) is the length of the scene.

Tiny world: one small cut-open place floating on a plain #5B6CF0 background, seen from above in isometric view. Point (x,y,z) in the world is drawn at X = 540 + (x-y)*74.5, Y = 900 + (x+y)*43 - z*86, for x and y from 0 to 6 and z up. Every block shows three sides: top lightest, the side facing left front the plain colour, the side facing right front darkest (about 25% darker). No outlines, no gradients. Draw from back to front (small x+y first). Many small things to find. Build another place (shop, street, bus, kitchen) from the same blocks when the story needs one. Colours: cream #FFE3CB, wood #E9A96C, teal #35B8B0, coral #FF7D6B, yellow #FFC531, dark #2A2350.
The page is one svg, viewBox="0 0 1080 1920", style="position:absolute;inset:0". Put ready people and things in it with [[name]] inside a <g transform="translate(x y) scale(s)">; `parts` lists them. Move a part with your own class on a <g> around it, never on the part itself. Change a mood by showing one part and hiding the other at the same moment (opacity with steps(1)).
Draw what is not in the kit yourself, in exactly this style and with these effects, so nobody can tell it apart. Think in shots: start wide, move the camera (one <g> around the whole world, scale and translate, ease-in-out over about .6s) to a close-up on what is being said, then on. Something new happens every 2 seconds.
Check that nothing floats or is cut off: people stand on the floor or sit on something, bodies end behind something or in legs, the background covers more than the page (draw it from -400 to 1480) so a camera move never shows an edge.
The captions are added by the program in this style, at y 1330 to 1600. Keep faces and what matters between y 200 and 1250. Below 1650 only floor or background.

## Effects
fill="url(#glow)" = warm lamp light; filter="url(#soft)" = big soft shadow under the world.

## Ready people
[[who-mood]], for example [[boy-shocked]]. A peg person sitting, turned to the left front. 0,0 is the seat: 70 wide, 120 above, 50 below. Scale 1 fits the room; in a close-up scale the whole world.
- who: grandpa (an old man with a white beard), mother (a woman), father (a man), girl (a small girl), boy (a young man; use him for the viewer, 'you')
- mood: happy, worried, shocked, laughing, sad

## Ready things
- [[room]]: a cut-open room with wooden floor, a night window on the left wall and curtains; place at 0 0. It fills x 80 to 1000, y 480 to 1450
- [[wall-things]]: pictures, a shelf and a clock for the right wall of the room; place at 0 0
- [[rug]]: round rug in the middle of the room; place at 0 0
- [[sofa]]: long sofa and a lit lamp along the right wall; place at 0 0. People sit at 536 912, 601 949, 666 986, 731 1024, 795 1061
- [[table]]: low table with books and cups on the rug; place at 0 0
- [[plant-cat-blocks]]: a plant, a sleeping cat and toy blocks; place at 0 0
- [[stool]]: a stool in front; place at 0 0. One person sits at 588 1236
- [[clouds]]: dots and drifting clouds for the empty background; place at 0 0, outside the camera group
- [[mosquito]]: flies to the right, 90 wide
