# Night Deliveries

A driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

You drive a car around a small city at night, seen from a camera behind the car like a modern driving game. The city has roads with lane lines and crosswalks, tall buildings with lit windows, parks with trees, and streetlights that light up the road. Everything is drawn with basic pygame shapes; there are no image files.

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
