# Night Deliveries

A driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

You drive a car around a small city at 2 AM, seen from a camera behind the car like a modern driving game. The city has roads with lane lines and crosswalks, tall buildings with scattered lit windows, parks with trees, and orange streetlights lining every road. Outside the light from your headlights and the streetlights, everything is dark. The car handles like a real (if forgiving) car: it has weight and momentum, its tires can lose grip, and it drifts a little in sharp turns. The weather changes between clear nights, light rain and heavy rain, with wet, reflective roads and puddles. Everything is drawn with basic pygame shapes; there are no image files.

## Weather

- **It changes by itself** between clear nights, light rain and heavy rain, every minute or two. It changes gradually, like real weather: the clouds roll in first, then the rain starts, and the rain stops before the sky clears. Press **F** to pick the weather yourself (clear, light rain, heavy rain, then back to changing by itself). The current weather is shown above the speedometer.
- **Rain** falls in 3D around the camera: close drops are long streaks and far ones are short, the wind slants them, and they stream towards you when you drive fast. At night you only see rain where light catches it, so the drops sparkle in your headlights and glow orange under the streetlights.
- **Wet roads** look darker and reflect the lights: streetlights, lit shop windows and windows, the delivery beacon, your own tail lights (red streaks behind the car) and a sheen where your headlights hit the road. The far end of the road reflects the glow of the sky. A dry road reflects only faintly.
- **Puddles** fill up while it rains (a few in light rain, more in heavy rain). They're darker than the road but reflect lights like mirrors, and raindrops make rings in them. After the rain stops, the road stays wet and the puddles take a few minutes to dry up.
- **Heavy rain** is darker and moodier: clouds hide the moon and stars (and glow faintly orange from the city lights), the distance disappears into haze, the haze around the streetlights gets brighter, and drops splash on the road.
- **Your car** throws up spray from a wet road, lit red by the tail lights.
- **Drops on the lens:** the camera floats behind the car rather than inside it, so instead of a windshield, raindrops land on the camera lens. Each one shows a tiny upside-down picture of what's behind it, the way a real drop bends light. They slide off after a few seconds, faster when you drive fast.
- The weather doesn't change the driving at all (the car handles exactly the same), the delivery beacon always shows through the haze, and the rain is drawn underneath the on-screen information.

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
| F | Change the weather |
| R | Reset the car |
| H | Hide or show the controls |
| Esc | Quit |

## How the 3D view works

The files:

- `main.py`: the game itself (city layout, car physics, delivery jobs, on-screen info)
- `renderer3d.py`: draws the 3D view, the lighting, wet-road reflections, puddles, skid marks and tire smoke
- `weather.py`: the changing weather and the falling rain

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

## How the weather works

`Weather` (in `weather.py`) keeps a few numbers between 0 and 1: how hard it's raining, how cloudy it is, how wet the road is and how full the puddles are. Each one moves slowly towards the value for the current weather. The rain can only be as heavy as the clouds allow, so clouds always come first. The road gets wet quickly but dries slowly.

- **Raindrops** are points in the 3D world in front of the camera. Each frame they fall a little, and each one is drawn as a line from where it is to where it was a moment ago, compared to the camera. That's why they slant in the wind, stretch out when you drive fast and smear when you turn. A drop's brightness comes from the light map, the same picture that lights the road: a drop is as bright as the road underneath it.
- **Reflections** are drawn as soft vertical streaks into a half-size picture. Each streak sits under the mirror image of its light: a light at height h appears as far below the bottom of its wall as it is above it. That picture is multiplied by a "shininess" picture (dim on a damp road, brighter on a wet one, brightest in puddles), stretched to full size and added to the road.
- **Haze:** in rain, everything is drawn as if it were further away, so it fades into the haze sooner. Anything that would be completely lost in the haze isn't drawn at all, which also saves the time needed for the rain.
- **Speed:** each part was timed. The slow approaches were replaced: rectangles drawn with blending, smooth stretching of pictures, and a see-through haze layer. In clear weather and heavy rain the game runs about as fast as before, and light rain costs a few milliseconds per frame.
