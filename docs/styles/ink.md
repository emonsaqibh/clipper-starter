# Ink doodle

Every scene is {design: {html, css}}. The general rules for scenes hold too: no scripts, links or outside files, no words in css, only words that are
in the script, var(--secs) is the length of the scene.

Ink doodle: a quick, funny drawing on white paper. Lines fill="none" stroke="#17171C" stroke-width="8" stroke-linecap="round" stroke-linejoin="round", slightly uneven and never quite straight; closed shapes are filled white so nothing shows through them. Black #17171C on white, and red #FF4B33 only for the one thing that matters now. Lines draw themselves: pathLength="1" stroke-dasharray="1 1" with stroke-dashoffset from 1 to 0. Much white space, few things, exaggerated movement, arrows, dotted trails and motion marks.
The page is one svg, viewBox="0 0 1080 1920", style="position:absolute;inset:0". Put ready people and things in it with [[name]] inside a <g transform="translate(x y) scale(s)">; `parts` lists them. Move a part with your own class on a <g> around it, never on the part itself. Change a mood by showing one part and hiding the other at the same moment (opacity with steps(1)).
Draw what is not in the kit yourself, in exactly this style and with these effects, so nobody can tell it apart. Think in shots: start wide, move the camera (one <g> around the whole world, scale and translate, ease-in-out over about .6s) to a close-up on what is being said, then on. Something new happens every 2 seconds.
Check that nothing floats or is cut off: people stand on the floor or sit on something, bodies end behind something or in legs, the background covers more than the page (draw it from -400 to 1480) so a camera move never shows an edge.
The captions are added by the program in this style, at y 1330 to 1600. Keep faces and what matters between y 200 and 1250. Below 1650 only floor or background.

## Effects
The whole drawing trembles by itself like hand-drawn film. No other effects.

## Ready people
[[who-mood]], for example [[boy-shocked]]. Round head, simple body, legs that dangle. 0,0 is the hip: 120 wide, 270 above it, 105 of legs below. The boy is the only one in red.
- who: grandpa (an old man with a white beard), mother (a woman), father (a man), girl (a small girl), boy (a young man; use him for the viewer, 'you')
- mood: happy, worried, shocked, laughing, sad

## Ready things
- [[mosquito]]: flies to the right, 150 wide
