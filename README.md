# Night Deliveries

A driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

You drive a car around a small city at 2 AM, seen from a camera behind the car like a modern driving game. The city has roads with lane lines and crosswalks, tall buildings with scattered lit windows, parks with trees, and orange streetlights lining every road. Outside the light from your headlights and the streetlights, everything is dark. The car handles like a real (if forgiving) car: it has weight and momentum, its tires can lose grip, and it drifts a little in sharp turns. The weather changes between clear nights, light rain and heavy rain, with wet, reflective roads and puddles. A few other cars drive around the city too, stopping at traffic lights. The money you earn from deliveries can be spent on upgrades for your car at Midnight Motors, the city's garage. The game starts on a home screen, and your progress is saved automatically, so you can carry on where you left off. Everything is drawn with basic pygame shapes; there are no image files.

## Home screen and saving

The game starts on a **home screen**. Behind the title, the city carries on at night: a camera glides slowly round the streets, past the traffic, the traffic lights and the garage, in whatever the weather is doing. There are three buttons:

1. **Continue** loads your saved game and puts you back where you were: same money, deliveries, upgrades, job and spot in the city. It shows what's in the save, for example "$435 · 12 deliveries · 3 upgrades (saved today at 22:41)". If there's no saved game yet, it's greyed out and can't be chosen.
2. **New Game** starts again from the beginning: $0, no deliveries, and a car with no upgrades, at the starting spot. If you already have a saved game, it asks first ("Start a new game? Your saved game will be replaced"), with **No** picked to be safe.
3. **Quit** closes the game.

Choose with W/S or the arrow keys and Enter, or with the mouse.

**Saving is automatic.** The game saves after every delivery, after buying an upgrade, when you take, pick up or cancel a job, when you drive out of the garage, every minute while you drive, when you press Esc to go back to the home screen, and when you close the window. A small "Progress saved" note appears at the bottom of the screen. The save remembers:

- your money, completed deliveries and all the money you've ever earned
- the upgrades you've bought at the garage
- the job you're doing (and whether the package is already in the car), and the jobs on offer
- where your car is, and how long you've played
- whether the headlights are on, and the weather if you picked one with F

The save is a JSON file called `savegame.json` in the game's folder. It isn't part of the project on GitHub (it's in `.gitignore`), because it belongs to whoever is playing. If it gets damaged, the home screen says so, Continue can't be used, and New Game replaces it.

## The garage

**Midnight Motors** is a garage on the ground floor of a building on the road where you start: drive straight ahead and it's on your right. Look for the upright neon "GARAGE" sign sticking out from the wall, the lit workshop with a car up on a lift, and the glowing blue box on the road in front of it. On the minimap it's the blue **G**.

- **Going in:** stop in the blue box (you have to slow right down, so you can't drive in by accident at speed). The garage menu opens and the game waits while you're inside.
- **The menu** shows your money, how your car performs right now, and the four upgrades. Each upgrade shows its price and exactly what the next level does, for example "Top speed: 105 km/h -> 112 km/h". A price is green if you can afford it and red (with how much more you need) if you can't. You can only buy an upgrade if you have enough money.
- **Buying:** choose with W/S or the arrow keys (or 1 to 4) and press Enter or Space, or click an upgrade with the mouse. Each upgrade has three levels, and the boxes next to its name fill up as you buy them.
- **Leaving:** press Esc (or click "Drive out") and drive away. To go back in, drive out of the box and stop in it again.

| Upgrade | What it does | Prices (levels 1, 2, 3) | No upgrades -> fully upgraded |
|---|---|---|---|
| Engine | More power at high speed | $60, $130, $220 | Top speed 105 -> 124 km/h |
| Acceleration | A stronger push from the engine | $50, $110, $190 | 0-80 km/h in 2.0 s -> 1.3 s |
| Handling | Grippier tyres and sharper steering at speed | $50, $110, $190 | Tyre grip +35%: the car turns sharper and slides less |
| Brakes | Stronger brakes | $40, $90, $160 | Stopping from 100 km/h: 21 m -> 16 m |

Everything together costs $1,400. Upgrades stay when you reset the car with R.

## Traffic

- **Other cars:** it's 2 AM, so there aren't many, but there are a few kinds: ordinary cars, small hatchbacks, taxis (with a lit sign on the roof), delivery vans and box trucks, in different colors.
- **How they drive:** they keep to the right-hand lane and leave a safe gap to the car in front. They slow down, stop and pull away smoothly, slow down for corners, and flash their blinkers before they turn. When a light turns green, they take a moment to react before moving off.
- **Every driver is different:** some like to go faster, some leave more space, some pull away quicker, and some will risk a yellow light when others would stop (taxi drivers are always in a hurry). Everyone drives a little slower in the rain.
- **Traffic lights** stand at every crossroads (the corners of the city don't need any). The two roads take turns: green, then yellow, then a moment with every light red so the crossroads can empty. Cars stop at the white stop line and wait for green. Like real traffic lights late at night, they notice waiting cars, including yours, and change for them. Cars turning left wait for oncoming traffic, and nobody drives into a crossroads that isn't clear.
- **Bumps:** you can crash into other cars. Your car bounces off (a van or a truck pushes back much harder than a small car) and its body jolts. The other driver stops for a moment with the hazard lights flashing, then drives on. Other drivers brake for you and leave extra room behind your car.
- **At night you see traffic by its lights:** headlights light up the road in front of each car, tail lights glow red (brighter when braking), and in the rain they reflect in the wet road, along with the red, yellow and green of the traffic lights. The minimap shows the other cars as grey dots.
- Cars that drive far away from you are quietly moved to a road nearer to you, out of sight, so the streets around you never feel empty.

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

The compass at the top of the screen points towards the marker (straight up means straight ahead), and the minimap in the bottom-left shows the whole city. Your money and completed deliveries are shown top right. Spend the money at the garage.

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
| Esc | Save and go back to the home screen (in the garage: drive out) |

In the garage: W/S or Up/Down to choose an upgrade, Enter or Space to buy it, 1 to 4 to pick one, or point and click with the mouse.

## How the 3D view works

The files:

- `main.py`: the game itself (city layout, car physics, delivery jobs, on-screen info)
- `renderer3d.py`: draws the 3D view, the lighting, wet-road reflections, puddles, skid marks and tire smoke
- `weather.py`: the changing weather and the falling rain
- `traffic.py`: the other cars, their drivers and the traffic lights
- `garage.py`: Midnight Motors: the upgrades, the garage menu and the garage in the 3D view
- `home.py`: the home screen, with the live city behind it
- `savegame.py`: reading and writing the save file
- `ui.py`: the neon writing and panels that the home screen and the garage share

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

## How the traffic works

The code is in `traffic.py`.

- **Roads:** the city's roads are a grid of crossroads. A car's route is a chain of pieces: a straight lane along a road, then a path through the next crossroads (straight on, or a quarter circle into the road on the left or right), then the next lane, and so on. At every crossroads the driver picks a way to go, but never back the way they came. The car's position is just how far along its current piece it is.
- **Driving:** each driver looks along their route for the nearest thing they might have to stop for: the car in front, your car, a red light, or a crossroads that isn't clear. Then they choose how hard to speed up or brake with the *Intelligent Driver Model*, a formula traffic engineers use to imitate real drivers:

  ```
  acceleration = a * (1 - (v / v0)^4 - (s* / s)^2)
  s* = minimum gap + v * headway + (extra if closing in fast)
  ```

  `v` is the car's speed, `v0` the speed the driver would like to go, `s` the gap to whatever is ahead and `s*` the gap the driver would like. With an empty road the car speeds up smoothly towards `v0`; as the gap shrinks it brakes gently and stops a little way behind. Every driver has their own `v0`, headway, acceleration and reaction time.
- **Traffic lights:** the two roads at a crossroads take turns. A road keeps its green until a car (or the player) turns up on the crossing road; then the light turns yellow, everything is red for a moment, and the other road gets green. To stop two cars getting in each other's way inside a crossroads, a car "books" it just before going in, and cars that would cross its path wait until it has left.
- **Bumps:** each car is a rectangle. Two rectangles overlap only if their shadows overlap along each of their four edge directions (the *separating axis test*), which also gives the shortest way to push them apart. Your car is pushed out and bounces off; how hard depends on how heavy the other vehicle is.
- **Speed:** the traffic adds about 2 milliseconds per frame. Distant traffic lights are drawn more simply (far away, only the light that's on is visible anyway), and the cars use simple box models like your car.

## How the garage works

The code is in `garage.py`.

- **Upgrades change the real physics.** The car's driving (`Car.step` in `main.py`) is controlled by a few settings: `ENGINE` (how hard the engine pushes), `ENGINE_FADE` and `MAX_SPEED` (how fast it can go), `GRIP`, `CORNERING_STIFFNESS` and `STEER_FADE` (how the tyres and steering behave) and `BRAKING`. Every upgrade level adds a fixed amount to some of these, on your car only. So an upgraded car is driven by exactly the same physics, just with a stronger engine, grippier tyres or bigger brakes.
- **The effects shown in the menu are measured, not made up.** The garage test-drives a copy of your car, with the upgrades you'd have, on an endless empty road: flat out to find the top speed and the time to 80 km/h, and braking hard from 100 km/h to find the stopping distance. Each result is remembered, so it's only measured once.
- **Going in:** every frame, the game checks whether your car is inside the blue box and almost stopped. While the menu is open, the rest of the game (your car, the traffic, the weather) waits, and the street you were on is kept, darkened, behind the menu.
- **The garage in 3D:** the workshop doorway, the car on the lift and the sign panel are added to the building's wall as extra "windows", so the renderer draws them, and their reflections in the wet road, like any other window. The neon signs are pictures of glowing letters, squeezed to the size the wall has on screen, and added to the picture so they glow.

## How saving works

- **What's saved:** `Game.save_data()` in `main.py` turns the progress into a dictionary, and `savegame.py` writes it to `savegame.json` as JSON (plain text you can open and read). It looks like this:

  ```json
  {
    "money": 435,
    "deliveries": 12,
    "total_earned": 1020,
    "play_time": 1834.5,
    "upgrades": {"engine": 2, "accel": 0, "handling": 0, "brakes": 1},
    "spent_at_garage": 280,
    "job": {"cargo": "Pizza", "pickup": "Luigi's Pizza", "dropoff": "Sunset Hotel", "reward": 45, "has_package": true},
    "job_offers": [...],
    "car": {"x": 1030.0, "y": 1300.0, "angle": 90.0},
    "headlights": true,
    "weather": "auto",
    "version": 1,
    "saved_at": "2026-12-01T22:41:07"
  }
  ```

  Jobs are saved by the names of their places, and looked up again when loading.
- **Saving safely:** the new save is written to a temporary file first, which then replaces the old one in one go. If the game crashed halfway through saving, the old save would still be there.
- **Loading carefully:** `Game.load_save()` checks every value. Anything missing, broken or impossible (like negative money, an upgrade level above 3, a place that doesn't exist, or a car inside a building) gets the value a new game would have, so an edited or damaged save can't crash the game. The upgrades are applied to the car's physics again, exactly as if you'd just bought them.
- **The home screen** (`home.py`) uses a second, separate copy of the city that never saves. A camera follows a loop of streets with rounded corners, and the renderer draws the city without a player's car. `App` in `main.py` switches between the home screen and the game.
