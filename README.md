# Night Deliveries

A driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

You drive a car around a small city at 2 AM, seen from a camera behind the car like a modern driving game. The city has roads with lane lines and crosswalks, tall buildings with scattered lit windows, parks with trees, and orange streetlights lining every road. Outside the light from your headlights and the streetlights, everything is dark. Everything is drawn with basic pygame shapes; there are no image files.

## Night lighting

- **Headlights:** they switch on automatically a moment after the game starts, with a quick flicker. They light up the road ahead with soft-edged beams and throw a patch of light onto walls you drive towards. Press L to turn them off and on.
- **Brake lights:** the tail lights glow dim red while driving and get much brighter (with a third brake light and red light on the road behind you) when you brake. White reverse lights come on when reversing.
- **Streetlights:** they line every road, mostly orange sodium lamps with a few white ones. Each one lights a pool on the road and reflects on the wet asphalt, and a few faulty ones sputter.
- **The city:** buildings are dark, with scattered lit windows (some flicker blue from a TV) and glowing shop fronts that light the sidewalk. Your car picks up orange light as you pass under streetlights.
- **Atmosphere:** a dark sky with a crescent moon and faint stars, haze in the distance, and slightly darker screen corners.

## How to run

1. Install Python 3.
2. Install pygame:
   ```
   pip install -r requirements.txt
   ```
3. Start the game:
   ```
   python main.py
   ```

## Delivery jobs

1. Three jobs are offered at a time (top right). Each has its own pickup shop, destination and reward. Longer trips pay more.
2. Press 1, 2 or 3 to take a job. A **green** beam of light and a ring on the road show where to pick up the package.
3. Drive into the green ring to collect it. An **orange** beam then shows where to deliver it.
4. Drive into the orange ring to complete the delivery and get paid. Three new jobs appear.

The compass at the top of the screen points towards the marker (straight up means straight ahead), and the minimap in the bottom-left shows the whole city. Your earnings and completed deliveries are shown top right.

## Controls

| Key | Action |
|---|---|
| W / Up arrow | Accelerate |
| S / Down arrow | Brake, then reverse |
| A, D / Left, Right arrows | Steer |
| 1, 2, 3 | Choose a delivery job |
| X | Cancel the current job |
| L | Headlights on/off |
| R | Reset the car |
| H | Hide or show the controls |
| Esc | Quit |

## How the 3D view works

The files:

- `main.py`: the game itself (city layout, car physics, delivery jobs, on-screen info)
- `renderer3d.py`: draws the 3D view

The game logic still works on a flat 2D map, as if looking down from above. The renderer turns that map into a 3D view with **perspective projection**. A camera floats behind the car, and every point is placed on screen with:

```
screen_x = center_x  + FOCAL * side / depth
screen_y = horizon_y + FOCAL * (camera_height - height) / depth
```

The further away something is (bigger `depth`), the smaller it gets and the closer it moves to the horizon. Buildings are boxes standing on the map, and the car is built from several 3D boxes: body, cabin, wheels, mirrors and spoiler, plus lights and a number plate. Everything is drawn from far to near (the "painter's algorithm"), so close things cover far ones. Distant things fade into a dark haze.

The road is lit with a **light map**. It's drawn in its fully lit colors and then multiplied by a picture of how much light falls on each spot. That picture starts almost black (dim blue moonlight), and the headlights, streetlights, shop windows and brake lights are painted into it as soft glows. Lit areas show their color, and everything else stays dark. Things that give off their own light (windows, lamps, tail lights) are drawn bright, and glows are added on top of them.
