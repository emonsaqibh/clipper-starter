# Clay friends

Every scene is {design: {html, css}}. The general rules for scenes hold too: no scripts, links or outside files, no words in css, only words that are
in the script, var(--secs) is the length of the scene.

Clay friends: soft clay forms with round corners, one colour each, lit from the top left. Nothing is thin or sharp. Colours: pink #FFC9D6, peach #FFB59E, blue #6E9BF5, coral #FF7F6B, green #4FBF8F, yellow #FFC23C, lilac #B98AF0, dark #3A2350 for eyes and mouths. Everything squashes and stretches: before a jump it gets flat, in the air it gets long, on landing flat again.
The page is one svg, viewBox="0 0 1080 1920", style="position:absolute;inset:0". Put ready people and things in it with [[name]] inside a <g transform="translate(x y) scale(s)">; `parts` lists them. Move a part with your own class on a <g> around it, never on the part itself. Change a mood by showing one part and hiding the other at the same moment (opacity with steps(1)).
Draw what is not in the kit yourself, in exactly this style and with these effects, so nobody can tell it apart. Think in shots: start wide, move the camera (one <g> around the whole world, scale and translate, ease-in-out over about .6s) to a close-up on what is being said, then on. Something new happens every 2 seconds.
Check that nothing floats or is cut off: people stand on the floor or sit on something, bodies end behind something or in legs, the background covers more than the page (draw it from -400 to 1480) so a camera move never shows an edge.
The captions are added by the program in this style, at y 1330 to 1600. Keep faces and what matters between y 200 and 1250. Below 1650 only floor or background.

## Effects
filter="url(#clay)" = big soft clay forms; "url(#limb)" = arms, small things; "url(#ball)" = eyes, tiny things; "url(#soft)" = a blurred shadow ellipse on the floor. Every form has one. Give a perfectly straight line some width as a rounded rect, or the effect does not draw.

## Ready people
[[who-mood]], for example [[boy-shocked]]. Round, with its face on its body. 0,0 is under its feet: 150 to 200 wide, 150 to 260 high. Sits and stands the same way.
- who: grandpa (an old man with a white beard), mother (a woman), father (a man), girl (a small girl), boy (a young man; use him for the viewer, 'you')
- mood: happy, worried, shocked, laughing, sad

## Ready things
- [[room]]: pink wall and floor (floor from y 1190) with a round rug; place at 0 0
- [[window]]: round night window, 412 across, 0,0 is its middle
- [[shelf]]: shelf with books and a plant, 330 wide, 0,0 top left of the board
- [[ceiling-lamp]]: hangs from 0,0; the shade is 400 to 550 below
- [[sofa]]: 900 wide; 0,0 is where its people stand, the floor 130 below
- [[stool]]: 0,0 is its top, 130 high
- [[mosquito]]: flies to the right, 160 wide
