# Night Deliveries

A simple 2D top-down driving game made with Python and pygame, for my Computer Science with AI class (built by vibecoding).

You drive a car around a small city at night. The city has roads, crosswalks, buildings, parks and streetlights, all drawn with basic pygame shapes.

## Delivery jobs

1. Three jobs are offered at a time (top right). Each has its own pickup shop, destination and reward. Longer trips pay more.
2. Press 1, 2 or 3 to take a job. A **green marker** shows where to pick up the package.
3. Drive into the green marker to collect it. An **orange marker** then shows where to deliver it.
4. Drive into the orange marker to complete the delivery and get paid. Three new jobs appear.

An arrow at the edge of the screen points to the marker when it's off screen, and the minimap in the bottom-left shows the whole city. Your earnings and completed deliveries are shown top right.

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
