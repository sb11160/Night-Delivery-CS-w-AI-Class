# Night Deliveries

A driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

**Play it in your browser:** https://sb11160.github.io/Night-Delivery-CS-w-AI-Class/ (click the page once to start).

**Project page:** https://claude.ai/artifact/MDnsoUJFkj1Jp5ogrDmnog (screenshots, the 12 versions, and every prompt given to the AI). All the prompts are also in [PROMPTS.md](PROMPTS.md).

You drive a car around a small city at 2 AM, seen from a camera behind the car like a modern driving game. The city has roads with lane lines and crosswalks, tall buildings with scattered lit windows, parks with trees, and orange streetlights lining every road. Outside the light from your headlights and the streetlights, everything is dark. The car handles like a real (if forgiving) car: it has weight and momentum, its tires can lose grip, and it drifts a little in sharp turns. The weather changes between clear nights, light rain and heavy rain, with wet, reflective roads and puddles. A few other cars drive around the city too, stopping at traffic lights. The money you earn from deliveries can be spent on upgrades for your car at Midnight Motors, the city's garage. The game starts on a home screen, and your progress is saved automatically, so you can carry on where you left off. You can hear it all too: the engine, the tyres, the rain, the city at night, and a car radio with four stations. The car runs on fuel, which you buy at gas stations around the city. Every delivery is for a customer (friendly, impatient, funny, grumpy, unusual or famous) who expects it within a time limit, comes to the door to talk to you when you arrive, and pays you depending on how quick you were. How well you do builds your reputation, which unlocks better jobs. Everything is drawn with basic pygame shapes; there are no image files.

## Home screen and saving

The game starts on a **home screen**. Behind the title, the city carries on at night: a camera glides slowly round the streets, past the traffic, the traffic lights and the garage, in whatever the weather is doing. There are three buttons:

1. **Continue** loads your saved game and puts you back where you were: same money, deliveries, upgrades, job and spot in the city. It shows what's in the save, for example "$435 · 12 deliveries · 3 upgrades · reputation 62", and when it was saved ("saved today at 22:41"). If there's no saved game yet, it's greyed out and can't be chosen.
2. **New Game** starts again from the beginning: $0, no deliveries, and a car with no upgrades, at the starting spot. If you already have a saved game, it asks first ("Start a new game? Your saved game will be replaced"), with **No** picked to be safe.
3. **Quit** closes the game.

Choose with W/S or the arrow keys and Enter, or with the mouse.

**Saving is automatic.** The game saves after every delivery, after buying an upgrade, when you take, pick up or cancel a job, when you drive out of the garage, every minute while you drive, when you press Esc to go back to the home screen, and when you close the window. A small "Progress saved" note appears at the bottom of the screen. The save remembers:

- your money, completed deliveries and all the money you've ever earned
- your reputation, how your deliveries went (early, on time, late, failed), your best streak, and the customers you've delivered to before (so they remember you)
- the upgrades you've bought at the garage
- the job you're doing (its kind and customer, whether the package is already in the car, and how long the customer has been waiting), and the jobs on offer
- where your car is, how much fuel is in the tank, and how long you've played
- whether the headlights are on, and the weather if you picked one with F

The save is a JSON file called `savegame.json` in the game's folder. It isn't part of the project on GitHub (it's in `.gitignore`), because it belongs to whoever is playing. If it gets damaged, the home screen says so, Continue can't be used, and New Game replaces it.

## Sound and the car radio

- **The engine** revs up as you speed up, and you hear an automatic gearbox change gear: higher revs when you accelerate hard, early changes when you're cruising. It's louder when you're on the gas, and it revs when you press the gas before the car gets going.
- **Tyres** rumble louder the faster you go, and hiss with spraying water on a wet road. **Brakes** squeal when you brake hard at speed, and tyres **screech** when they skid (less on a wet road). Bumping into a car or a wall makes a thud, or a crash for a big one.
- **Rain** patters in light rain and roars in heavy rain, the **wind** gusts, and there's the low **hum of the city**: far-off traffic on big roads. Heavy rain drowns the city out, and thunder rolls in the distance now and then.
- **Now and then something happens far off,** from the left or the right: a police siren, a car horn, a freight train, a motorbike going by, or the clock tower striking two. Only one at a time, never the same one twice in a row, and at least 20 seconds apart.
- **Other cars** close by can be heard on the side they're on.
- **Little sounds** for picking up a package, getting paid for a delivery, fitting an upgrade at the garage and moving round the menus. Inside the garage, the street sounds are muffled.
- **Customers "talk"** in little cartoon-style blips while their words appear, in a low, middle or high voice depending on what they're like. A clock **ticks** in the last 10 seconds before a deadline, and a delivery ends with a till and bells (plus a sparkle of coins when you're early), a sad "wah-wah" when you're late, or the click and busy tone of a customer hanging up when it fails.

**The car radio** has four stations, each with its own original music:

| Station | Music |
|---|---|
| 88.1 Midnight FM | Synthwave: a driving bass, sparkling arpeggios, big drums and a lead tune |
| 94.5 Lo-Fi Lane | Slow, lazy lo-fi beats with jazzy electric piano chords and vinyl crackle |
| 101.3 Velvet Jazz | A late-night jazz blues: walking bass, piano, vibraphone and brushes, with swing |
| 106.9 Night Drift | Calm ambient music: slow chords that swell and fade, with soft bells |

Press **Q** to turn the radio on or off and **E** to change station (Shift+E goes back one); you hear the hiss of tuning in between. The station shows above the weather. **-** and **=** turn the volume down and up, and **M** mutes all sound (both work on the home screen too, where Midnight FM plays softly). The volume, mute and radio are remembered in `settings.json`.

**All the sounds and music are original and royalty-free.** None of them are recordings: `tools/make_sounds.py` builds every one from scratch with maths (see "How the sound works" below) and saves them as WAV files in the `sounds/` folder. Any of them can be replaced by another sound with the same name (WAV or OGG), for example a royalty-free recording. If a sound file is missing or broken, the game just plays without it (a missing radio station shows "No signal"), and on a computer with no sound at all the game runs silently.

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

## Fuel and gas stations

- **The fuel tank** holds 50 litres. It empties slowly as you drive: a little just to keep the engine running, and more the faster and harder you drive. A full tank lasts about **ten minutes** of normal driving (around fifteen deliveries), about twelve if you drive gently and seven if you drive flat out everywhere. Parked, the engine uses hardly any.
- **The fuel gauge** is next to the speedometer: a bar from empty to full and the litres left.
- **Warnings:** at 20% the gauge turns orange, a chime sounds and a message tells you the nearest gas station. While you're low, an orange pump on the compass points to it, with its distance, and it flashes on the minimap. At 10% there's a second warning and the gauge flashes red. In the very last litre, the engine starts to cough and loses power for a moment now and then.
- **Running out:** the engine stops (and goes quiet), so the car can't speed up any more, though the brakes and steering still work. Coast to a gas station if one is close, or press **T** to call a **tow truck**. It takes you to the nearest station for $15 (or whatever money you have) and leaves you 5 litres, so you can never get stuck with no fuel and no money. (A station gives you 5 litres free if you arrive with an empty tank and no money.)
- **The gas stations:** there are four **Luna Fuel** stations around the city (the orange pumps on the minimap). Each has a canopy with bright white lights over the pump lane, two pumps on the sidewalk, and a tall sign with a crescent moon and the price, which you can see down the street. Stop in the **orange box** under the canopy to use the pump.
- **At the pump:** fuel costs **$1 a litre**. The pump's screen shows the price, how much this sale has cost so far, your money and the fuel in your tank. Choose **$10 of fuel**, **$20 of fuel** or **fill up** (with 1, 2, 3 or Enter, or the mouse). If you can't afford a full tank, the fill-up uses all your money. You pay first, like a real pay-at-the-pump, then the fuel flows in (with the pump humming). Press **Esc** to drive off. The game waits while you're at the pump, and saves when you've filled up.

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

Or play the web version in a browser, with nothing to install: https://sb11160.github.io/Night-Delivery-CS-w-AI-Class/

## The web version

The web version runs the very same Python code, inside the browser. It's made with **pygbag**, which runs Python itself in the browser (Python compiled to WebAssembly) together with a web version of pygame. Running there, Python is about four times slower than on a computer, so a few things are different (`LITE` in `renderer3d.py`):

- The 3D view is drawn at three-quarter size (768 x 540) and smoothly stretched to fill the screen. The writing on top (the HUD, the menus, the customers) and the name tags over places ("GAS: stop in the box", "DELIVER: ...") are drawn at full size afterwards, so they stay sharp.
- The city is drawn less far into the distance (the fog closes in sooner), and there are fewer raindrops.
- A slow frame is allowed to count for up to 1/15 of a second (instead of 1/20), so the game doesn't go into slow motion.
- **Sound:** the sounds are OGG files instead of WAV, because browsers can't play the WAVs (they're also a quarter of the size). Browsers play sound at 48,000 samples a second, but the game's sounds are made at 22,050. At first the browser converted them while playing, and the quick way it does that adds a faint hiss of high, false pitches, which sounded like static (measured in the browser: energy at 11 to 16 kHz, where the sounds have none). Now `tools/build_web.py` converts every sound to 48,000 in advance with a Fourier transform (which adds nothing), so nothing is converted while playing. A sound whose peaks would go past the loudest a file can hold after that is turned down a touch (the light rain by 1.6 dB) instead of being clipped, which would crackle. The browser mixes the sound between frames, so it uses a much bigger sound buffer (8,192 samples, about a fifth of a second, instead of 512): with the small one the sound ran out between frames and crackled. The game stops whenever the page isn't on screen, but its rain and engine sounds would carry on over and over. So the game counts its frames, and a small JavaScript "watchdog" pauses the sound whenever the count stops going up for more than about half a second, and starts it again when the game does. Quit stops the sound completely.
- Your progress is saved in the browser's own storage (`localStorage`) instead of `savegame.json`.
- The game loop in `main.py` is `async`: at the end of every frame it hands control back to the browser so the frame can be shown. On a computer that makes no difference.

**Making it fast enough.** Measured in the browser, the first try ran at about 7 frames a second. Timing every part of a frame showed where the time went, and these changes (most of which help on a computer too) brought it to about 25:

| Change | Frames a second |
|---|---|
| First try (full size) | 7.5 |
| 3D view at half size, nearer fog | 17 |
| Panels behind the writing made by darkening the screen, instead of blending a see-through picture every frame; scale2x instead of smooth stretching | 23 |
| Each panel's writing drawn once and reused until it changes; the renderer only looks at things in the squares of the map near the camera (`Grid` in `renderer3d.py`) instead of all 1,700 road markings every frame | 25 |
| 3D view at three-quarter size with smooth stretching (much less pixelated); the panels' backgrounds darkened on the smaller picture before it's stretched; the light map stretched the quick way | 24 |

The pictures stay exactly the same as before these speed-ups: a test draws 40 random views of the city with the old renderer and the new one, and they match pixel for pixel. (All figures were measured at the same spot in the city.)

To build it: `pip install pygbag soundfile`, then `python tools/build_web.py`. That copies the code into `build/night-deliveries/`, converts the sounds, and runs pygbag, which puts the web page (`index.html` and the game packed in a file) in `build/night-deliveries/build/web/`. Those files are on the `gh-pages` branch of this repository, which GitHub Pages turns into the website.

## Delivery jobs

1. Three jobs are offered at a time (top right). Each has its own pickup shop, destination, customer, pay and time limit. Longer trips pay more.
2. Press 1, 2 or 3 to take a job. A **green** beam of light and a ring on the road show where to pick up the package.
3. Drive into the green ring to collect it. The clock starts now: an **orange** beam shows where to deliver it, and the time left is shown under the compass and top right.
4. Drive into the orange ring to deliver it. You pull up, the customer comes to the door, and you get paid. New jobs appear.

The compass at the top of the screen points towards the marker (straight up means straight ahead), and the minimap in the bottom-left shows the whole city. Your money, deliveries and reputation are shown top right. Spend the money at the garage.

## Customers, deadlines and reputation

**Kinds of job.** Most jobs have a time limit, which starts when you pick the package up. How long you get depends on how far it is by road, how many corners there are on the way, the kind of job and the customer:

| Kind | Pay | Time limit |
|---|---|---|
| RELAXED | 85% | None: take as long as you like |
| (normal) | 100% | Comfortable if you drive steadily (9 to 36 seconds) |
| URGENT | 160% | Tight (8 to 28 seconds): you'll have to hurry. Changes your reputation 1.5 times as much |
| VIP | 220% | Tight (9 to 25 seconds), for famous customers, who tip well. Changes your reputation 1.5 times as much |

Pizza and medicine are more often urgent; books and parcels are more often relaxed. Impatient customers give you less time, friendly ones more.

**How it went.** When the clock is running, it turns orange in the last third, and a clock ticks in the last 10 seconds. You'll see "Hurry!", then "You're late!", then "Very late!" if things go wrong.

| You deliver it... | Grade | Pay | Reputation |
|---|---|---|---|
| in 3/4 of the time limit or less | EARLY | full pay + 25% bonus | +4 |
| within the time limit | ON TIME | full pay | +2 |
| up to 1.5 times the time limit | LATE | 60% | -4 |
| up to 2 times the time limit | VERY LATE | 30% | -8 |
| not at all (the customer cancels at 2 times the time limit) | FAILED | nothing | -12 |
| (a relaxed job, any time) | DELIVERED | full pay | +1 |

Customers may tip you too: friendly ones tip well, impatient ones only when you're early, grumpy ones hardly ever, and famous ones a lot. Pressing **X** before the pickup cancels the job (-2 reputation). With the package already in the car, X abandons it, which counts as a failed delivery, so you have to press X twice.

**The customers.** There are 22 customers, each with their own look (drawn with shapes, like everything else) and personality:

- **Friendly** (Mrs. Okafor, Grandpa Walt, Nurse Priya, Benny): kind, patient, tip well.
- **Impatient** (Mr. Grant, Tina from IT, Coach Barrett): give you less time and only tip when you're early.
- **Funny** (Big Dave, Marco, Lulu): jokes, whatever happens.
- **Grumpy** (Mr. Hollis, Agnes): hard to please, rarely smile.
- **Unusual** (Professor Moth, Count Vladimir, Zed and his cat Captain Whiskers, Astro Steve in a space helmet, Madame Zora the fortune teller): very strange, each with lines of their own, and they give you odd gifts (a moth-shaped biscuit, a very old gold coin...).
- **Famous** (DJ Nova, Mayor Whitfield, Chef Laurent, rock star Jett Blaze, author Ada Quill): only order VIP jobs.

When you arrive, the game waits while the customer opens the door (or, when a delivery fails, phones you). Their face shows how they feel (delighted, happy, annoyed, angry), their words appear a letter at a time (press Enter or Space to see them all, then again to carry on), and a receipt shows the time, the pay, any bonus, cut or tip, and your new reputation, with a stamp saying how it went. There are over 150 lines and 39 ways to answer the door, picked so a line never comes round again until the others have been said. Customers remember you: if you delivered to them before, they say so, and they remember whether you were late.

**Reputation** goes from 0 to 100, starting at 50, and is shown top right as stars (one star for every 20). It decides which jobs you're offered:

| Reputation | Rank | What you get |
|---|---|---|
| 0+ | Unreliable | Only 2 jobs on offer, paying 80% |
| 20+ | Rookie | 3 jobs, paying 90% |
| 40+ | Reliable | URGENT jobs and unusual customers; full pay |
| 60+ | Trusted | VIP jobs for famous customers; 110% pay |
| 80+ | Legendary | 125% pay, and more VIP jobs |

Top right also shows how many of your deliveries were early, on time, late and failed, your streak of good deliveries in a row, and what the next rank unlocks.

## Controls

| Key | Action |
|---|---|
| W / Up arrow | Accelerate |
| S / Down arrow | Brake (hold when stopped to reverse) |
| A, D / Left, Right arrows | Steer |
| Space | Handbrake (for drifting) |
| 1, 2, 3 | Choose a delivery job |
| X | Cancel the current job (with the package in the car: press twice to abandon it) |
| Enter / Space | Show all of what a customer says, then carry on |
| L | Headlights on/off |
| F | Change the weather |
| Q | Car radio on/off |
| E | Next radio station (Shift+E: back one) |
| - / = | Volume down / up |
| M | Mute all sound |
| T | Call a tow truck (when you've run out of fuel) |
| R | Reset the car |
| H | Hide or show the controls |
| Esc | Save and go back to the home screen (in the garage: drive out) |

In the garage: W/S or Up/Down to choose an upgrade, Enter or Space to buy it, 1 to 4 to pick one, or point and click with the mouse.

## How the 3D view works

The files:

- `main.py`: the game itself (city layout, car physics, delivery jobs, on-screen info)
- `customers.py`: the customers (how they look, what they say), deadlines, grades and pay, and your reputation
- `renderer3d.py`: draws the 3D view, the lighting, wet-road reflections, puddles, skid marks and tire smoke
- `weather.py`: the changing weather and the falling rain
- `traffic.py`: the other cars, their drivers and the traffic lights
- `garage.py`: Midnight Motors: the upgrades, the garage menu and the garage in the 3D view
- `home.py`: the home screen, with the live city behind it
- `savegame.py`: reading and writing the save file
- `ui.py`: the neon writing and panels that the home screen and the garage share
- `audio.py`: everything you hear, and the car radio
- `fuel.py`: the fuel tank, the gas stations (and their pumps) and the tow truck
- `tools/make_sounds.py`: makes all the sounds and music in `sounds/` (only needed to change them)
- `tools/build_web.py`: builds the web version (see "The web version")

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
    "reputation": {"value": 62, "stats": {"early": 5, "on_time": 4, "relaxed": 2, "late": 1, "very_late": 0,
                                          "failed": 0, "cancelled": 1},
                   "streak": 3, "best_streak": 6, "customers": {"Mrs. Okafor": {"visits": 2, "last": "early"}}},
    "upgrades": {"engine": 2, "accel": 0, "handling": 0, "brakes": 1},
    "spent_at_garage": 280,
    "job": {"cargo": "Pizza", "pickup": "Luigi's Pizza", "dropoff": "Sunset Hotel", "reward": 70, "kind": "urgent",
            "customer": "Coach Barrett", "time_limit": 14, "has_package": true, "clock": 6.5},
    "job_offers": [...],
    "car": {"x": 1030.0, "y": 1300.0, "angle": 90.0},
    "headlights": true,
    "weather": "auto",
    "version": 1,
    "saved_at": "2026-12-01T22:41:07"
  }
  ```

  Jobs are saved by the names of their places and customer, and looked up again when loading (their pay and time limit are worked out again the same way). A save from before customers and deadlines still loads: you start on 50 reputation, and a job that was in progress carries on with no time limit.
- **Saving safely:** the new save is written to a temporary file first, which then replaces the old one in one go. If the game crashed halfway through saving, the old save would still be there.
- **Loading carefully:** `Game.load_save()` checks every value. Anything missing, broken or impossible (like negative money, an upgrade level above 3, a place that doesn't exist, or a car inside a building) gets the value a new game would have, so an edited or damaged save can't crash the game. The upgrades are applied to the car's physics again, exactly as if you'd just bought them.
- **The home screen** (`home.py`) uses a second, separate copy of the city that never saves. A camera follows a loop of streets with rounded corners, and the renderer draws the city without a player's car. `App` in `main.py` switches between the home screen and the game.

## How the sound works

**Making the sounds** (`tools/make_sounds.py`, run once with `python tools/make_sounds.py`). A sound is a list of numbers between -1 and 1, 22,050 of them for every second, telling the speaker how far to move. Everything is built from a few simple pieces:

- **Tones** are waves that repeat. A sine wave is a pure tone; adding its "harmonics" (waves 2, 3, 4... times as fast) gives a richer one, like a saw or square wave.
- **Noise** is random numbers. A **filter** shapes it: keeping only the low part makes a rumble (road, thunder, the city), keeping the high part makes a hiss (rain, spraying water), and a "resonant" filter makes it whistle at one pitch (wind, a screeching tyre).
- **Rain** is a soft, fairly dark hiss plus hundreds of separate drops. Each drop is a tiny tap that rings for a moment at its own pitch (like rain on a car roof). At first each drop was a burst of plain noise, and hundreds of those a second, with a bright hiss, sounded like radio static rather than rain; the new rain has far less energy at high pitches (about 8 dB less from 4 to 8 kHz, and 16 dB less above that).
- **Envelopes** shape the volume over time (a quick start, a slow fade), and **reverb** adds lots of quiet, delayed copies, like echoes off buildings, which makes far-away sounds sound far away.
- **The engine:** a four-cylinder engine fires twice every turn, so at 900 rpm it makes 30 thumps a second and at 6,500 rpm about 217: that's its pitch. Each firing is slightly stronger or weaker than the last (real engines are never perfectly even), plus the roar of the exhaust. Seven of these are made, at different engine speeds.
- **Loops** (the engine, rain, wind...) are made so their end joins seamlessly onto their start, so they can repeat for ever without a click.
- **The music** is written note by note in code: chords, bass lines, melodies (some made up by the computer, moving up and down a scale) and drums (a kick drum is a deep tone that quickly drops in pitch; a snare and hi-hats are bursts of noise). Notes are placed on a beat grid, with "swing" for the jazz and lo-fi stations.

**Playing them** (`audio.py`). Each looping sound plays all the time on its own channel, and every frame its volume is turned up or down to match the game, smoothly, so nothing clicks or piles up:

- The engine's speed comes from a pretend automatic gearbox: `rpm = speed in km/h x gear ratio`. It changes up at about 5,600 rpm when you're accelerating hard (3,000 when cruising) and down when the revs fall below 1,500. All seven engine loops play at once, and only the two nearest the engine's speed are heard, blended so the total loudness stays the same.
- Sounds that play once (sirens, chimes, crashes) each have a channel of their own kind, so a new one replaces the old instead of stacking up, and bumps have a short pause so one crash makes one sound.
- The radio streams its music from a file with `pygame.mixer.music`, so only one station plays at a time. Volume and mute apply to everything.
- Every sound is looked up by name when the game starts. A missing or broken file just leaves that sound out, and if the computer has no sound device at all, the sound system switches itself off and the game runs silently.

## How fuel works

The code is in `fuel.py`.

- **Using fuel:** every frame, the tank loses `(0.003 + 0.00065 x speed x (0.6 + 0.8 x gas)) x time` litres. The first part keeps the engine running; the second grows with speed (in pixels per second), and is 60% when you're coasting and 140% with your foot flat down. These numbers were chosen by test-driving: in a test that drives up and down a long road, stopping at red lights now and then, a full tank lasts about 10 minutes.
- **Running out:** the car's physics has a `power` setting (in `Car.step`, the engine's push is multiplied by it). It's 1 normally, 0 when the tank is empty, and in the last litre it drops to 0.25 for a moment every so often (the engine coughing).
- **The stations** are worked out from a city block and one side of it: the box in the lane next to the curb, the canopy reaching from the sidewalk out over the lane, the pillars, the pumps and the sign. They're drawn the same way as the garage (as an "extra" for the renderer). The canopy lights are added to the streetlights' list, so they light up cars underneath them too.
- **Paying:** prices are rounded to the nearest dollar (at least $1), because money in the game is whole dollars.

## How customers, deadlines and reputation work

The code is in `customers.py`, and the job list and the clock are in `main.py`.

- **The way by road:** the roads are a grid, so `road_route()` finds the shortest way from the pickup to the drop-off: to a crossroads at one end of the pickup's road, along one road and round one corner to a crossroads at one end of the drop-off's road, then to the drop-off. It tries each end of both roads and keeps the shortest, and counts the corners.
- **Fair time limits:** a test drives every one of the 48 pickup-to-drop-off routes with the real car, using a computer driver that steers along the route and slows down for corners. Driving carefully (about 72 km/h on the straights, 26 km/h round corners), the time always came out as 0.6 s + distance / 278 + 0.4 s for each corner, to within 0.3 s. A person also has to turn round at the pickup, get past traffic and find the way, so the game takes a "typical player" to be a bit slower: `6 s + distance / 210 + 1 s for each corner`. The time limit is the 6 seconds plus the rest multiplied by the job's "slack" (1.25 for a normal job, 0.9 for urgent, 1.0 for VIP) and the customer's patience (0.85 impatient, 1.15 friendly, 0.9 famous). The test checks that careful driving is always on time for normal jobs, and fast driving always on time for urgent and VIP ones.
- **The grade** is just the time taken divided by the time limit: 0.75 or less is early, up to 1 on time, up to 1.5 late, up to 2 very late. At 2 the customer gives up.
- **What they say:** the lines are kept in lists for each personality and grade, with `{cargo}` filled in ("my pizza", "my flowers"). Unusual and famous customers also have lines of their own. The last 60 lines said are remembered, and a line isn't picked again while it's in that list (unless every line for that case has been said), so they don't repeat. Each customer's last grade is saved, so a returning customer can say "You again... you were late last time."
- **The faces** are drawn with circles, lines and polygons: a head, hair (bald, short, long, a bun, curly, spiky, a bob, wild or slicked back), and one extra thing each (glasses, a cap, a top hat, a chef's hat, headphones, a space helmet, a vampire's collar, a cat on the shoulder...). The eyebrows, eyes and mouth change with their mood, and they blink.
- **Voices:** each "syllable" is a buzzing tone (like vocal cords) passed through two resonant filters set to the two loudest pitches of a vowel ("ah", "oh", "ee"). Those pitches ("formants") are what make vowels sound different in real speech. There are three of each in a low, middle and high voice, and one plays every few letters while the words appear.
