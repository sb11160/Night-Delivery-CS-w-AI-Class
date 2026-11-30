# Night Deliveries

A driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

You drive a car around a small city at 2 AM, seen from a camera behind the car like a modern driving game. The city has roads with lane lines and crosswalks, tall buildings with scattered lit windows, parks with trees, and orange streetlights lining every road. Outside the light from your headlights and the streetlights, everything is dark. The car handles like a real (if forgiving) car: it has weight and momentum, its tires can lose grip, and it drifts a little in sharp turns. Everything is drawn with basic pygame shapes; there are no image files.

## Driving

- **Weight and momentum:** the car pulls away smoothly, picks up speed quickly at first and then more slowly towards its top speed, and keeps rolling when you let go of the gas.
- **Steering:** the steering wheel turns smoothly rather than snapping. At low speed the car can turn tightly; at high speed the front wheels can't turn as far, so it's steadier and you need to slow down for sharp corners.
- **Grip and drifting:** the tires grip the road up to a limit. Turn sharply at speed and the back of the car slides out a little, leaving skid marks on the road. Let go of the steering and it straightens up by itself.
- **Braking:** the brakes bite firmly and the nose dips, then the body rocks back once you stop. Braking in a turn makes the back of the car light, so it can slide out more.
- **Accelerating:** the nose lifts a little and the car turns a bit wider.
- **Reversing:** hold S when stopped. After a short pause the car shifts into reverse (the speedometer shows R and the reverse lights come on). It's slower in reverse, and steering works the other way round, like a real car. Press W to brake and shift back into drive.
- **Handbrake (Space):** locks the back wheels, so the tail swings out. Use it for handbrake turns and drifts, with skid marks and tire smoke.
- **The car's body** leans on its springs: it dips forwards when braking, squats when accelerating and leans out in corners. The front wheels turn with the steering.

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
| S / Down arrow | Brake (hold when stopped to reverse) |
| A, D / Left, Right arrows | Steer |
| Space | Handbrake (for drifting) |
| 1, 2, 3 | Choose a delivery job |
| X | Cancel the current job |
| L | Headlights on/off |
| R | Reset the car |
| H | Hide or show the controls |
| Esc | Quit |

## How the 3D view works

The files:

- `main.py`: the game itself (city layout, car physics, delivery jobs, on-screen info)
- `renderer3d.py`: draws the 3D view, the lighting, skid marks and tire smoke

The game logic still works on a flat 2D map, as if looking down from above. The renderer turns that map into a 3D view with **perspective projection**. A camera floats behind the car, and every point is placed on screen with:

```
screen_x = center_x  + FOCAL * side / depth
screen_y = horizon_y + FOCAL * (camera_height - height) / depth
```

The further away something is (bigger `depth`), the smaller it gets and the closer it moves to the horizon. Buildings are boxes standing on the map, and the car is built from several 3D boxes: body, cabin, wheels, mirrors and spoiler, plus lights and a number plate. Everything is drawn from far to near (the "painter's algorithm"), so close things cover far ones. Distant things fade into a dark haze.

The road is lit with a **light map**. It's drawn in its fully lit colors and then multiplied by a picture of how much light falls on each spot. That picture starts almost black (dim blue moonlight), and the headlights, streetlights, shop windows and brake lights are painted into it as soft glows. Lit areas show their color, and everything else stays dark. Things that give off their own light (windows, lamps, tail lights) are drawn bright, and glows are added on top of them. Skid marks are drawn onto the road before the light map, so, like the road, you only see them where there's light.

## How the driving physics works

The car's position and **velocity** (the direction and speed it's actually moving) are kept separately from the direction it's **pointing**. Every frame (in `Car.step` in `main.py`):

1. The velocity is split into a **forward** part (along the car) and a **sideways** part (sliding).
2. The **engine, brakes and drag** change the forward part. The engine's push fades as the car speeds up, and drag grows with speed, so acceleration tapers off smoothly near top speed.
3. **Steering** turns the car using the "bicycle model" of a real car:

   ```
   turn rate = forward speed * tan(front wheel angle) / wheelbase
   ```

   The faster the car goes, the less the front wheels can turn, so it's less twitchy at speed. Going backwards turns the car the other way, just like a real car.
4. The car has turned, but its momentum hasn't, so part of its movement is now **sideways**. The **tires** remove that sideways sliding, but only up to their grip limit. In a sharp turn at speed, the tires can't keep up, so the back slides out (a drift) until they catch it again. Braking and the handbrake lower the grip of the back tires, so the tail slides out more.
5. The car moves. If it would hit a building, it slides along the wall or bounces back.

The pedals and steering wheel move towards what the keys ask for a little at a time, which smooths everything out. The body's tilt (pitch and roll) is a spring that is pulled towards how hard the car is braking, accelerating and turning. Long frames are split into shorter physics steps, so the car drives the same at any frame rate.
