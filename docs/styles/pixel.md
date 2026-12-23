# Pixel quest

Every scene is {design: {html, css}}. The general rules for scenes hold too: no scripts, links or outside files, no words in css, only words that are
in the script, var(--secs) is the length of the scene.

Pixel quest: the story as an old console game: a score bar with hearts, enemies, levels, a prize. The svg has viewBox="0 0 180 320" and shape-rendering="crispEdges", so one unit is one big pixel; everything sits on whole numbers. Draw with 1-unit squares joined in paths (M x y h w v h ...). Only these colours: #1B1433, #FFFFFF, #E3A273, #C07F52, #F0435E, #FF7FB0, #FFD23F, #F08A24, #37C978, #1F8F6A, #3B7BFF, #2747B8, #9B5DE5, #CDB4FF, #F6E7CF, #B9C3E0, #3A2A55, #8D2F6B, #6B4A3A, #5CE1E6. Movement jumps a whole pixel at a time: animation-timing-function steps(n) or step-end, never smooth. The camera only cuts, and only at scale 1 or 2. Dark outline #1B1433 around what matters.
The page is one svg, style="position:absolute;inset:0". Put ready people and things in it with [[name]] inside a <g transform="translate(x y) scale(s)">; `parts` lists them. Move a part with your own class on a <g> around it, never on the part itself. Change a mood by showing one part and hiding the other at the same moment (opacity with steps(1)).
Draw what is not in the kit yourself, in exactly this style and with these effects, so nobody can tell it apart. Think in shots: start wide, move the camera (one <g> around the whole world, scale and translate, ease-in-out over about .6s) to a close-up on what is being said, then on. Something new happens every 2 seconds.
Check that nothing floats or is cut off: people stand on the floor or sit on something, bodies end behind something or in legs, the background covers more than the page (draw it from -40 to 220) so a camera move never shows an edge.
The captions are added by the program in this style, at y 235 to 281 of the 320. Keep faces and what matters between y 40 and 228. Below 285 only floor or background.

## Effects
None. No blur, no gradients, no round corners, no see-through colours.

## Ready people
[[who-mood]], for example [[boy-shocked]]. A game figure from the front. 0,0 is between its feet: 22 pixels wide, 29 high.
- who: grandpa (an old man with a white beard), mother (a woman), father (a man), girl (a small girl), boy (a young man; use him for the viewer, 'you')
- mood: happy, worried, shocked, laughing, sad

## Ready things
- [[mosquito]]: a flying enemy, 16 by 9 pixels, 0,0 top left
- [[question]]: a big question mark, 11 by 13 pixels, 0,0 top left
- [[room]]: a room at night: wall, window, picture, lamp, floor from y 209; place at 0 0
- [[sofa]]: blue sofa from x 2 to 150; people's feet at y 207; place at 0 0
- [[stool]]: a stool at x 153 to 175, top at y 194; place at 0 0
- [[heart-full]]: 7 by 7 pixels, for the score bar
- [[heart-empty]]: 7 by 7 pixels
- [[score-bar]]: the empty bar at the top, 37 high; hearts and counters go at y 22; place at 0 0
