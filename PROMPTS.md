# Prompts Log

Every prompt given to the AI (Claude Code) for this project, word for word and in order.

## Setup (Git and GitHub)

1. i am going to be working on a project for my computer science class, which will be vibecoded. u will be using that cs w. ai folder as the directory
2. Next part of this assignment.

   Install git in that directory.  This turns the directory into a repository (repo) under version control.
3. Yes, install it
4. *(screenshot of my GitHub profile)* can u use this info and do it. let me know if u need any more info. ill let u know what the next steps are after this
5. 1. Sign up for GitHub, if you haven't already, and sign into it. (Most of you have already signed up for GitHub for Education)
   2. Give Codex an initial prompt to build something in the directory. Have it build it as a website initially (it tends to do that by default).

   these are the next steps right i have the github account already, i am not going to give the initial prompt yet because i have to figure out like the github stuff first cause we are going to be pushing work to github. what should i do
6. *(screenshot of the new GitHub repo page)* this is what i made so far, let me know when u are connected. also how can i get the folder out of onedrive for no future conflicts
7. would puting it on desktop be fine
8. where is that projects thing i cant find that
9. u can do that sure but tell me how to get there after taht
10. Yes, delete it
11. *(screenshot of the assignment steps 5–12)* these are the next steps, codex should be claude code. i will give my initial prompt but i wanted to make sure that everything is good and that we are good to go before i do that. double check github the files, connection to github and everything and then i will go ahead
12. Yes, log them

## Building the project

### Version 1: the first playable game

13. Create a simple 2D top-down driving game in Python using pygame called “Night Deliveries.”

    The player controls a car driving around a small nighttime city. Use WASD or arrow keys to accelerate, reverse, and steer the car.

    For now, create a basic city environment with roads and buildings, a controllable car, and simple driving physics. Display the game title and basic controls on screen.

    Keep the graphics simple using pygame shapes and colors. Make sure the game runs properly and is playable.

    make sure u commit and push ( we will be doing this each iteration of the prompt when we change and improve the project )

14. run it for me so i can play, i dont understand how to run it

### Version 2: delivery missions

15. I want to make Night Deliveries feel more like an actual game. Add a basic delivery mission system where the player can choose between 3 different delivery jobs, each with a different pickup location, destination, and reward.

    Once a job is selected, show the pickup location on the map. After collecting the package, show the delivery destination. When the player reaches the destination, complete the delivery and reward them with money.

    Display the active mission and current earnings on the screen. Make the locations easy to identify with colored markers.

    Keep the existing driving mechanics and city design intact. Make sure everything works with the current code rather than rebuilding the game from scratch.

    Also, add this prompt word for word to PROMPTS.md, run the game to check that everything works, and commit and push the changes to GitHub.

### Version 3: third-person pseudo-3D view

16. I want to make Night Deliveries look and feel more realistic. I don’t want the current top-down camera anymore.

    Change the game to a third-person driving perspective, with the camera positioned behind the player’s car looking forward at the road, similar to a modern driving game.

    Use Pygame and Python to create a pseudo-3D effect. The road should have perspective and extend toward a horizon, with buildings, sidewalks, streetlights, and other city details giving the environment depth.

    Make the car visible from behind, positioned toward the bottom of the screen, and have the camera follow its movement.

    Keep the nighttime atmosphere, with darker surroundings and visible streetlights. Improve the car’s appearance so it looks more like an actual vehicle rather than a simple shape.

    Focus primarily on the camera, perspective, and graphics in this update. we are staying in python remember

    Before making changes, examine the existing code and figure out the best way to adapt it without breaking the project. Keep the existing work where possible, and make sure the new version is playable.

### Version 4: night lighting

17. Improve the nighttime visuals in Night Deliveries. Add realistic-looking headlights that illuminate the road in front of the player’s car and make the environment darker outside the illuminated areas.
    Add streetlights along the roads, glowing windows on buildings, and subtle lighting effects. Make the headlights turn on automatically when the game starts. Also add working brake lights that become brighter when the player brakes.
    I want the city to feel atmospheric and immersive, like driving through a city at 2 AM.
    Keep everything in Python and Pygame. Preserve the existing camera and driving mechanics, and make sure the lighting works with the current perspective.

### Version 5: realistic driving physics

18. Improve the driving physics in Night Deliveries to make controlling the car feel more realistic.

    Add smoother acceleration and deceleration, more natural steering, and realistic braking. The car should have a sense of weight and momentum rather than instantly changing direction or speed.

    Make steering less responsive at higher speeds and introduce a subtle drifting effect when turning sharply. Add different handling behavior when accelerating, braking, and reversing.

    Keep the controls intuitive and enjoyable. I want the driving to feel immersive without becoming unnecessarily difficult.

    Preserve the existing camera, lighting, and environment. Do not remove any features that are already working.

    Keep everything in Python and Pygame, and test the changes to make sure the driving mechanics work properly.

### Version 6: rain and changing weather

19. Add a realistic rain system to Night Deliveries. Rain should fall across the screen with different intensities, and the road should appear wet and reflective.

    Add subtle reflections from streetlights, headlights, and illuminated buildings on the road. Include occasional puddles and make the environment feel darker and more atmospheric during heavy rain.

    The weather should change between clear nights, light rain, and heavy rain. Add a subtle windshield rain effect if appropriate for the current camera perspective.

    Make sure the rain doesn’t interfere with driving controls or gameplay. Preserve all existing features and keep everything in Python and Pygame.

    Focus on visual quality and performance, making the weather feel natural rather than overly exaggerated.

### Version 7: traffic and traffic lights

20. Add AI-controlled traffic to Night Deliveries to make the city feel more alive.

    Introduce other vehicles that drive along the roads, follow traffic lanes, and maintain reasonable distances from each other. They should be able to slow down, stop, and accelerate naturally.

    Add basic traffic lights at intersections so vehicles can stop at red lights and continue when they turn green.

    Make sure other vehicles interact with the player’s car through basic collision detection. Add some variation in vehicle appearance, speed, and behavior so traffic doesn’t feel repetitive.

    Keep the traffic relatively light because the game takes place late at night.

    Preserve all existing features, including the camera, driving physics, lighting, and weather systems. Keep everything in Python and Pygame, and make sure the traffic system runs smoothly without significantly affecting performance.

### Version 8: the garage and car upgrades

21. Add a garage system to Night Deliveries where players can spend the money they earn from deliveries to upgrade their car.

    Create a garage location in the city that the player can visit. When they enter it, display a garage menu with different upgrade options.

    Include upgrades for engine performance, acceleration, handling, and braking. Each upgrade should have a price, and the player should only be able to purchase it if they have enough money.

    Make sure purchased upgrades actually affect the car’s driving performance. Display the player’s current money and the effects of each upgrade.

    Keep the garage visually consistent with the nighttime atmosphere of the game. Preserve all existing features and make sure the garage works with the current third-person camera and driving system.

    Use Python and Pygame only. Examine the existing code before implementing this so that upgrades integrate with the current car physics and money system.

22. Try again

### Version 9: home screen and saved games

23. Create a proper home screen for Night Deliveries that appears whenever the game is launched.
    The home screen should have the game title and a visually appealing nighttime city background. Include three options:

    1. Continue: Loads the player’s previously saved progress and returns them to the game.
    2. New Game: Starts a fresh game with the original starting money, car, and progress.
    3. Quit: Closes the game.

    Implement a save system using JSON that remembers the player’s money, completed deliveries, car upgrades, and other important progress.
    Automatically save progress when appropriate, such as after completing deliveries or purchasing upgrades.
    If no saved game exists, make the Continue option unavailable. Add a confirmation before starting a new game if existing saved progress would be overwritten.
    Make the home screen visually consistent with the nighttime atmosphere of Night Deliveries. Ensure the existing gameplay, camera, driving physics, and other features continue working.
    Use Python and Pygame, and keep the code organized. Test that saving, loading, and starting a new game all work correctly.

### Version 10: sound and the car radio

24. Add an audio system to Night Deliveries to make the driving experience more immersive.

    Include realistic sound effects for the car engine, acceleration, braking, and driving in the rain. Add ambient nighttime city sounds such as distant traffic, wind, and occasional background noises.

    Introduce a car radio that the player can turn on and off while driving. Include a few different fictional radio stations with different types of background music.

    Allow the player to switch between radio stations using keyboard controls. Add a volume setting so players can adjust the audio.

    Make sure the sounds play at appropriate times and do not overlap unnecessarily. Include an option to mute the audio.

    Preserve all existing gameplay features and integrate the audio system into the current project structure. Use Python and Pygame, and make sure the game still runs properly if an audio file is missing.

    use royalty free audios

25. run it for me

### Version 11: fuel and gas stations

26. Add a fuel management system to Night Deliveries.

    The player’s car should have a fuel tank that gradually empties while driving. Display the current fuel level on the HUD.

    When fuel gets low, show a warning to the player. If the car runs out of fuel, it should no longer accelerate and the player must reach a gas station or restart from an appropriate location.

    Add interactive gas stations around the city where players can refuel their cars by spending money. Display the refueling cost and current fuel level.

    Make fuel consumption reasonable so players aren’t constantly forced to refuel. The system should add an extra layer of realism without making the game frustrating.

    Integrate this with the existing money, driving, and city systems. Preserve all existing features and make sure everything works correctly.

27. play it

28. start the game

### Version 12: customers, deadlines and reputation

29. Add a customer interaction, delivery deadline, and reputation system to Night Deliveries.

    Each delivery should have a deadline or time limit. Customers should expect their packages within a certain amount of time, with different deliveries having different deadlines depending on distance and difficulty.

    Introduce a reward system based on delivery performance:

    * Early deliveries should earn bonus payments.
    * On-time deliveries should receive the full payment.
    * Late deliveries should receive reduced payments and negatively affect reputation.
    * Extremely late or failed deliveries should result in larger reputation penalties.

    Not every delivery needs to have a deadline. Include some relaxed deliveries without time limits and urgent deliveries that offer higher rewards.

    Give delivery customers different personalities. Some should be friendly, impatient, unusual, or funny. When the player arrives at a destination, display a short interaction with the customer, including dialogue and delivery confirmation.

    Introduce a reputation system that changes based on delivery performance. Higher reputation should unlock better-paying jobs and more interesting customers, while lower reputation could limit available opportunities.

    Add variety to customer dialogue so interactions don’t feel repetitive. Display the player’s current reputation somewhere in the HUD or player menu.

    Make sure reputation and delivery progress are saved alongside existing game progress.

    Preserve all existing features and integrate this system into the current delivery mechanics. Use Python and Pygame, and test everything to ensure it works properly.

30. run it

## Handing it in

31. 1. Ask Claude to make a shareable URL of your project hosted on claude's servers, or somewhere else shareable.
    2. Share the URL and  the GitHub with me electronically over email, as well as all of the prompts that were fed to the AI.


    lets do these, i will share the url, prompt, and github with my professor myself

32. Yes, make it playable

33. so is it not in the github yet im confused

34. Yes, finish it

35. can u finish it now

36. the sound is really bad on the browser and the quality is bad too, also after closing it i am just heraing a random static sound continuously

37. there is still some static going on in the background. also can u try to improve the quality. it looks a little pixelated. otherwise it is good.
