# Paper theatre

Every scene is {design: {html, css}}. The general rules for scenes hold too: no scripts, links or outside files, no words in css, only words that are
in the script, var(--secs) is the length of the scene.

Paper theatre: everything is cut from flat coloured paper and laid in layers, each with its own shadow. No outlines, no gradients, slightly uneven edges. Colours: peach #F8AE9A, teal #2F7F79 and #48A79F, brick #D9573F, yellow #FFC531, cream #FFF6E6, navy #1D2A4D. It is filmed at 12 pictures a second, so moves are short and snappy with a small overshoot.
The page is one svg, viewBox="0 0 1080 1920", style="position:absolute;inset:0". Put ready people and things in it with [[name]] inside a <g transform="translate(x y) scale(s)">; `parts` lists them. Move a part with your own class on a <g> around it, never on the part itself. Change a mood by showing one part and hiding the other at the same moment (opacity with steps(1)).
Draw what is not in the kit yourself, in exactly this style and with these effects, so nobody can tell it apart. Think in shots: start wide, move the camera (one <g> around the whole world, scale and translate, ease-in-out over about .6s) to a close-up on what is being said, then on. Something new happens every 2 seconds.
Check that nothing floats or is cut off: people stand on the floor or sit on something, bodies end behind something or in legs, the background covers more than the page (draw it from -400 to 1480) so a camera move never shows an edge.
The captions are added by the program in this style, at y 1330 to 1600. Keep faces and what matters between y 200 and 1250. Below 1650 only floor or background.

## Effects
filter="url(#s1)" = small paper shadow, for small pieces; filter="url(#s2)" = deeper shadow, for big pieces. Every piece of paper has one.

## Ready people
[[who-mood]], for example [[boy-shocked]]. Sits, seen from the front. 0,0 is the seat: 150 wide, 320 above it, 160 of legs below.
- who: grandpa (an old man with a white beard), mother (a woman), father (a man), girl (a small girl), boy (a young man; use him for the viewer, 'you')
- mood: happy, worried, shocked, laughing, sad

## Ready things
- [[grandpa-standing]]: an old man with a white beard, standing. 0,0 is the hip: 150 wide, 320 above it, 154 of legs below.
- [[mother-standing]]: a woman, standing. 0,0 is the hip: 150 wide, 320 above it, 154 of legs below.
- [[father-standing]]: a man, standing. 0,0 is the hip: 150 wide, 320 above it, 154 of legs below.
- [[girl-standing]]: a small girl, standing. 0,0 is the hip: 150 wide, 320 above it, 154 of legs below.
- [[boy-standing]]: a young man; use him for the viewer, 'you', standing. 0,0 is the hip: 150 wide, 320 above it, 154 of legs below.
- [[wallpaper]]: the wall of a room with a skirting board at y 1092 to 1138; place at 0 0
- [[floor]]: wooden floor from y 1130 down, with a rug; place at 0 0
- [[window]]: a night window with curtains, 580 wide 480 high, 0,0 is its top left corner
- [[picture]]: a framed picture, 230 by 190, 0,0 top left
- [[ceiling-lamp]]: hangs from 0,0; the shade is 330 to 430 below
- [[plant]]: 0,0 is the bottom of the pot, 430 high
- [[sofa]]: 830 wide; 0,0 is the middle of the seat, the feet 130 below; people go on top of it
- [[stool]]: 0,0 is the seat, 130 below to the floor
- [[mosquito]]: flies to the right, 130 wide, 0,0 is its middle
