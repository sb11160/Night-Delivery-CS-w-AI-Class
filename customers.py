"""
Customers, deadlines and reputation for Night Deliveries
========================================================
Every delivery is for a customer, and every customer is different: some are
friendly, some impatient, some funny, some grumpy, and some... unusual. When
you arrive they come to the door and talk to you, and you get a receipt.

Deadlines
---------
Most jobs have a time limit. The clock starts when you pick the package up
(from then on, the customer is waiting). How long you get depends on:
  * how far it is by road, and how many corners there are on the way
  * the kind of job: RELAXED jobs have no time limit at all; URGENT and VIP
    jobs pay a lot more but give you a lot less time
  * the customer: impatient ones give you less time, friendly ones more

How it went (the "grade"):
  EARLY      in 3/4 of the time or less    full pay + 25% bonus   reputation +4
  ON TIME    within the time limit         full pay               reputation +2
  LATE       up to 1.5 x the time limit    60% of the pay         reputation -4
  VERY LATE  up to 2 x the time limit      30% of the pay         reputation -8
  FAILED     the customer gives up at 2 x the time limit (or you abandon
             the package): no pay                                 reputation -12
  (RELAXED jobs are always "delivered": full pay, reputation +1)
URGENT and VIP jobs change your reputation half as much again, both ways.
Customers may give you a tip too, depending on what they're like.

Reputation
----------
A number from 0 to 100 (you start with 50), shown as stars. It decides
which jobs you're offered:
   0+  Unreliable  only 2 jobs on offer, which pay 80%
  20+  Rookie      3 jobs on offer, paying 90%
  40+  Reliable    URGENT jobs and unusual customers; full pay
  60+  Trusted     VIP jobs for famous customers; 110% pay
  80+  Legendary   125% pay
"""

import math
import random
from collections import deque, namedtuple

import pygame

from ui import glass_panel, neon_frame, TextCache

# ----------------------------------------------------------------------------
# Reputation and ranks
# ----------------------------------------------------------------------------
START_REPUTATION = 50
MAX_REPUTATION = 100
UNUSUAL_FROM = 40            # unusual customers start ordering at this reputation

# lowest: the reputation you need; pay: how much of a job's normal pay you're
# offered; jobs: how many jobs are on offer; kinds: the kinds of job you're offered
Rank = namedtuple("Rank", "lowest name pay jobs kinds unlocks")
RANKS = [
    Rank(0, "Unreliable", 0.8, 2, ("relaxed", "standard"), ""),
    Rank(20, "Rookie", 0.9, 3, ("relaxed", "standard"), "a 3rd job offer, 90% pay"),
    Rank(40, "Reliable", 1.0, 3, ("relaxed", "standard", "urgent"), "URGENT jobs, full pay"),
    Rank(60, "Trusted", 1.1, 3, ("relaxed", "standard", "urgent", "vip"), "VIP jobs, 110% pay"),
    Rank(80, "Legendary", 1.25, 3, ("relaxed", "standard", "urgent", "vip"), "125% pay"),
]

# ----------------------------------------------------------------------------
# Kinds of job, and their time limits
# ----------------------------------------------------------------------------
# How long a typical player takes from the pickup to the drop-off:
#   START_TIME + the distance by road / CRUISE + TURN_TIME for every corner.
# These come from a test: a computer driver drove every route in the city
# with the real car. Driving carefully (about 72 km/h on the straights, 26 km/h
# round corners) it took 0.6 s + distance / 278 + 0.4 s a corner. A person
# also has to turn round at the pickup, get past traffic and find the way,
# so this is a bit slower than the computer: about 1.3 times as long, plus 5 seconds.
START_TIME = 6.0             # seconds to get going (turning round, pulling out)
CRUISE = 210.0               # average speed, in pixels a second (about 52 km/h)
TURN_TIME = 1.0              # seconds lost at each corner

# slack: the time limit is START_TIME, plus the typical player's driving time
# multiplied by this (and by the customer's patience).
# pay: how much more (or less) it pays than a normal job.
# stakes: how much the job changes your reputation (1.5 = half as much again).
# weight: how often it's offered (when your rank allows it).
Kind = namedtuple("Kind", "key label color pay slack stakes weight")
KINDS = {
    "relaxed": Kind("relaxed", "RELAXED", (120, 200, 255), 0.85, None, 1.0, 25),
    "standard": Kind("standard", "", (225, 225, 235), 1.0, 1.25, 1.0, 45),
    "urgent": Kind("urgent", "URGENT", (255, 95, 80), 1.6, 0.9, 1.5, 22),
    "vip": Kind("vip", "VIP", (255, 205, 80), 2.2, 1.0, 1.5, 14),
}
# Some things are more often needed in a hurry than others.
HURRIED_CARGO = ("Pizza", "Medicine")
UNHURRIED_CARGO = ("Books", "Parcel")


def time_limit(route, turns, kind, customer):
    """How many seconds the customer gives you (None = no time limit).

    route is the distance by road (pixels) and turns the number of corners
    on the way. Rounded up to a whole second. (Turning round at the pickup
    takes as long whoever the customer is, so only the driving is squeezed.)"""
    kind = KINDS[kind]
    if kind.slack is None:
        return None
    driving = route / CRUISE + turns * TURN_TIME
    return math.ceil(START_TIME + driving * kind.slack * PERSONALITIES[customer.personality].patience)


def job_pay(base, kind, rate):
    """What a job pays: the normal price for the distance, times the kind of
    job, times your rank's pay rate. Rounded to $5 (and never below $10)."""
    return max(10, 5 * round(base * KINDS[kind].pay * rate / 5))


def clock(seconds):
    """Seconds as minutes and seconds, e.g. 75 -> "1:15"."""
    seconds = max(0, int(math.ceil(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


# ----------------------------------------------------------------------------
# How a delivery went
# ----------------------------------------------------------------------------
EARLY = 0.75                 # in this much of the time limit or less: early
LATE = 1.5                   # up to this much: late (after that: very late)
GIVE_UP = 2.0                # the customer cancels the order at this much
EARLY_BONUS = 0.25           # early deliveries pay 25% more
CANCEL_PENALTY = 2           # reputation lost for cancelling a job before the pickup

# pay: the part of the pay you get; reputation: the change in reputation
Grade = namedtuple("Grade", "key title pay reputation color mood")
GRADES = {
    "early": Grade("early", "EARLY", 1.0, 4, (90, 235, 140), "delighted"),
    "on_time": Grade("on_time", "ON TIME", 1.0, 2, (140, 220, 255), "happy"),
    "relaxed": Grade("relaxed", "DELIVERED", 1.0, 1, (140, 220, 255), "happy"),
    "late": Grade("late", "LATE", 0.6, -4, (255, 180, 60), "annoyed"),
    "very_late": Grade("very_late", "VERY LATE", 0.3, -8, (255, 110, 70), "angry"),
    "failed": Grade("failed", "FAILED", 0.0, -12, (255, 70, 70), "angry"),
}
GOOD_GRADES = ("early", "on_time", "relaxed")


def grade_for(elapsed, limit):
    """The grade for delivering after `elapsed` seconds with this time limit."""
    if limit is None:
        return "relaxed"
    ratio = elapsed / limit
    if ratio <= EARLY:
        return "early"
    if ratio <= 1.0:
        return "on_time"
    if ratio <= LATE:
        return "late"
    return "very_late"


# ----------------------------------------------------------------------------
# The customers
# ----------------------------------------------------------------------------
# patience: their time limits are multiplied by this. tips: the tip they give
# for each grade. voice: how high their voice is (the "talking" blips).
Personality = namedtuple("Personality", "key label color patience tips voice")
PERSONALITIES = {
    "friendly": Personality("friendly", "Friendly", (120, 230, 140), 1.15,
                            {"early": 10, "on_time": 6, "relaxed": 6, "late": 2, "very_late": 0}, "mid"),
    "impatient": Personality("impatient", "Impatient", (255, 130, 90), 0.85,
                             {"early": 8, "on_time": 0, "relaxed": 0, "late": 0, "very_late": 0}, "high"),
    "funny": Personality("funny", "Funny", (255, 215, 90), 1.0,
                         {"early": 6, "on_time": 4, "relaxed": 4, "late": 1, "very_late": 0}, "mid"),
    "grumpy": Personality("grumpy", "Grumpy", (175, 165, 210), 1.0,
                          {"early": 3, "on_time": 0, "relaxed": 0, "late": 0, "very_late": 0}, "low"),
    "unusual": Personality("unusual", "Unusual", (205, 130, 255), 1.0,
                           {"early": 7, "on_time": 4, "relaxed": 4, "late": 1, "very_late": 0}, "low"),
    "celebrity": Personality("celebrity", "Celebrity", (255, 200, 90), 0.9,
                             {"early": 40, "on_time": 20, "relaxed": 20, "late": 0, "very_late": 0}, "high"),
}
REGULAR = ("friendly", "impatient", "funny", "grumpy")

# What a customer looks like: skin and hair colors, hairstyle, shirt color,
# and one extra thing (glasses, a hat, a cat...).
Look = namedtuple("Look", "skin hair style shirt extra")
SKIN = [(255, 222, 190), (238, 196, 156), (205, 150, 110), (160, 102, 68), (112, 72, 48), (226, 178, 138)]
HAIR = {"black": (34, 28, 28), "brown": (96, 62, 36), "blonde": (226, 192, 112), "grey": (165, 165, 172),
        "white": (236, 236, 240), "red": (178, 72, 40), "purple": (150, 84, 210), "blue": (70, 140, 235)}

# gift: something odd an unusual customer gives you with the tip.
Customer = namedtuple("Customer", "name personality look gift")
CUSTOMERS = [
    Customer("Mrs. Okafor", "friendly", Look(SKIN[4], HAIR["grey"], "bun", (150, 60, 96), "glasses"), None),
    Customer("Grandpa Walt", "friendly", Look(SKIN[0], HAIR["white"], "bald", (82, 112, 165), "glasses"), None),
    Customer("Nurse Priya", "friendly", Look(SKIN[2], HAIR["black"], "long", (88, 190, 180), None), None),
    Customer("Benny", "friendly", Look(SKIN[1], HAIR["brown"], "curly", (232, 140, 60), None), None),
    Customer("Mr. Grant", "impatient", Look(SKIN[0], HAIR["brown"], "short", (52, 56, 72), "tie"), None),
    Customer("Tina from IT", "impatient", Look(SKIN[2], HAIR["black"], "bob", (72, 92, 142), "headset"), None),
    Customer("Coach Barrett", "impatient", Look(SKIN[4], HAIR["black"], "short", (205, 60, 60), "cap"), None),
    Customer("Big Dave", "funny", Look(SKIN[1], HAIR["red"], "spiky", (62, 142, 72), None), None),
    Customer("Marco", "funny", Look(SKIN[5], HAIR["black"], "curly", (240, 200, 80), "moustache"), None),
    Customer("Lulu", "funny", Look(SKIN[3], HAIR["blue"], "bob", (232, 92, 162), "bow"), None),
    Customer("Mr. Hollis", "grumpy", Look(SKIN[0], HAIR["grey"], "bald", (102, 92, 82), "moustache"), None),
    Customer("Agnes", "grumpy", Look(SKIN[1], HAIR["white"], "bun", (122, 102, 142), "glasses"), None),
    Customer("Professor Moth", "unusual", Look(SKIN[1], HAIR["white"], "wild", (122, 112, 82), "monocle"),
             "a moth-shaped biscuit"),
    Customer("Count Vladimir", "unusual", Look((236, 232, 228), HAIR["black"], "slick", (40, 22, 32), "cape"),
             "a very old gold coin"),
    Customer("Zed and Captain Whiskers", "unusual", Look(SKIN[2], HAIR["purple"], "spiky", (62, 62, 72), "cat"),
             "a sticker covered in cat hair"),
    Customer("Astro Steve", "unusual", Look(SKIN[0], HAIR["brown"], "short", (230, 230, 236), "helmet"),
             "a packet of space ice cream"),
    Customer("Madame Zora", "unusual", Look(SKIN[3], HAIR["black"], "long", (132, 40, 122), "scarf"),
             "a fortune: 'you will find a parking space'"),
    Customer("DJ Nova", "celebrity", Look(SKIN[3], HAIR["blue"], "short", (22, 22, 32), "headphones"), None),
    Customer("Mayor Whitfield", "celebrity", Look(SKIN[0], HAIR["grey"], "short", (40, 50, 92), "tophat"), None),
    Customer("Chef Laurent", "celebrity", Look(SKIN[1], HAIR["brown"], "short", (240, 240, 240), "chef"), None),
    Customer("Jett Blaze", "celebrity", Look(SKIN[2], HAIR["black"], "spiky", (30, 30, 30), "sunglasses"), None),
    Customer("Ada Quill", "celebrity", Look(SKIN[4], HAIR["black"], "bun", (102, 40, 62), "glasses"), None),
]
CUSTOMER_BY_NAME = {customer.name: customer for customer in CUSTOMERS}

# ----------------------------------------------------------------------------
# What customers say
# ----------------------------------------------------------------------------
# {cargo} becomes what you delivered ("pizza", "flowers"...). Lines are
# picked at random, but never one you've seen recently, so it stays fresh.

DOOR = {      # what they do when you arrive
    "friendly": ["*waves from the doorway*", "*hurries out in fluffy slippers*", "*opens the door with a big smile*",
                 "*is waiting on the porch with a cup of tea*", "*calls 'Coming!' and jogs down the stairs*"],
    "impatient": ["*is already on the doorstep, tapping a foot*", "*yanks the door open before you knock*",
                  "*looks at a watch, then at you, then at the watch*", "*is pacing up and down the pavement*",
                  "*holds out a hand without looking up from a phone*"],
    "funny": ["*answers the door in a dinosaur costume*", "*does a drum roll on the door frame*",
              "*bows deeply as you walk up*", "*is wearing sunglasses. At 2 AM.*",
              "*pretends to faint with happiness*"],
    "grumpy": ["*opens the door just a crack*", "*sighs loudly before the door even opens*",
               "*glares at you over a pair of reading glasses*", "*is wearing a dressing gown and a frown*",
               "*grumbles something about the noise*"],
    "unusual": ["*opens the door very, very slowly*", "*is standing in the dark, perfectly still*"],
    "celebrity": ["*a bodyguard opens the door first*", "*a camera flash goes off somewhere behind you*"],
}
CUSTOMER_DOOR = {
    "Professor Moth": ["*is studying a moth on the porch light*", "*opens the door holding a butterfly net*"],
    "Count Vladimir": ["*appears in the doorway without a sound*", "*sweeps a long cape aside dramatically*"],
    "Zed and Captain Whiskers": ["*opens the door holding a large orange cat*", "*the cat answers the door first*"],
    "Astro Steve": ["*waves a big glove through a space helmet visor*", "*walks out in slow motion, like on the moon*"],
    "Madame Zora": ["*opens the door before you even knock*", "*is gazing into a crystal ball on the doorstep*"],
    "DJ Nova": ["*answers with headphones on, nodding to a beat*"],
    "Mayor Whitfield": ["*shakes your hand like it's election day*"],
    "Chef Laurent": ["*opens the door wiping hands on an apron*"],
    "Jett Blaze": ["*lowers a pair of sunglasses to look at you*"],
    "Ada Quill": ["*opens the door with a pen behind one ear*"],
}

LINES = {
    "friendly": {
        "early": ["Already? You must have flown here! Thank you so much!",
                  "Oh, wonderful, my {cargo} - and so quick! You're a star.",
                  "I'd only just put the kettle on! Here, a little something for you.",
                  "Early! You've made my whole night, honestly.",
                  "That was fast! Drive safely out there, OK?"],
        "on_time": ["Right on time. Thank you, dear!",
                    "Perfect timing - you're a lifesaver.",
                    "There it is! Thanks for coming out so late at night.",
                    "Lovely, thank you. Mind the puddles on your way back!"],
        "relaxed": ["No rush at all - but thank you for bringing it!",
                    "Ah, my {cargo}! Thanks, I wasn't in any hurry.",
                    "There you are! I hope you had a nice drive.",
                    "Thank you! Take care out there tonight."],
        "late": ["Oh, there you are! I was starting to worry. Thanks anyway.",
                 "A bit late, but these things happen. Thank you.",
                 "Traffic, was it? Never mind - thanks for getting it here.",
                 "I'd nearly given up! Still, better late than never."],
        "very_late": ["I'd almost gone to bed... but thank you for coming.",
                      "Goodness, that took a while! Is everything alright?",
                      "Very late, dear. I'm not cross - just tired.",
                      "Well, it's here now. I suppose that's what counts."],
        "failed": ["Hello? I'm so sorry, I can't wait any longer - I've cancelled it.",
                   "I waited and waited... I'll order again another night. Bye now.",
                   "Oh dear, it's ever so late. Let's just cancel it, shall we?"],
    },
    "impatient": {
        "early": ["Finally, someone who understands the word 'fast'. Here.",
                  "Huh. Early. I'm... actually impressed. Take this.",
                  "Now THAT is service. I'm telling everyone about you.",
                  "Early! Don't let it go to your head. But here's a tip."],
        "on_time": ["On time. Good. Bye.",
                    "Just made it. I was timing you, you know.",
                    "Right on the deadline. Cutting it close, aren't we?",
                    "Fine. That'll do. Next time, faster."],
        "relaxed": ["'No rush', I said. I didn't mean THAT little rush.",
                    "I've been waiting by the door this whole time. Anyway. Thanks.",
                    "Took your time, didn't you? Well, I DID say no rush."],
        "late": ["Late. LATE! Do you know what time it is?",
                 "I've been watching your dot on the map. You took the long way.",
                 "My {cargo} is late, and I'm leaving a review.",
                 "Late. I'll be timing the next one, believe me."],
        "very_late": ["Do you know how long I've been standing here? Don't answer that.",
                      "Unbelievable. I could have walked there and back. Twice.",
                      "This is the slowest delivery in the history of deliveries.",
                      "I'm writing a very strongly worded email about this."],
        "failed": ["Forget it. I've cancelled. Don't bother coming.",
                   "That's it, I'm done waiting. Order cancelled!",
                   "You had ONE job. Cancelled!"],
    },
    "funny": {
        "early": ["Early?! Are you a delivery driver or a wizard?",
                  "You got here so fast, my {cargo} is still surprised.",
                  "Speed demon! Here's a tip: never race a pigeon. Oh, and some money.",
                  "That was quicker than my internet!"],
        "on_time": ["Right on time! I'd high-five you, but I'm holding my {cargo}.",
                    "Ta-da! The {cargo} has landed. Thanks, captain!",
                    "On time! You deserve a medal. I don't have one, so... imagine one.",
                    "Perfect! Ten points to you. I'm keeping score."],
        "relaxed": ["Ah, my {cargo}! I forgot I ordered it. Best surprise ever.",
                    "No rush, I said, and you took me SO seriously. Respect.",
                    "You're here! I was practising my 'thank you' face. How's this one?"],
        "late": ["Late? Don't worry, I'll just pretend my clock is wrong.",
                 "I aged three years waiting. Look, a grey hair!",
                 "Did you take the scenic route? Was it nice? Did you take photos?",
                 "I waited so long I gave the doormat a name. Meet Gerald."],
        "very_late": ["I started writing a song about waiting for you. It's very sad.",
                      "I thought you'd been taken by aliens! Were you? Be honest.",
                      "So late it's nearly early again. Nearly.",
                      "My {cargo} and I have been through a lot tonight."],
        "failed": ["Hello, this is the waiting-for-my-{cargo} department. We're closed!",
                   "I waited so long my {cargo} probably retired. Cancelling, bye!",
                   "Plot twist: I cancelled it. Bye!"],
    },
    "grumpy": {
        "early": ["Early. Hmph. Suppose that's something. Here.",
                  "Didn't expect you this soon. Don't expect a smile.",
                  "Hm. Quick. Fine. Here's a little extra. Don't tell anyone."],
        "on_time": ["Mm. On time. Good.",
                    "About time. Literally. Off you go.",
                    "Fine. Close the gate on your way out.",
                    "It's here. I'm not going to dance about it."],
        "relaxed": ["Hmph. Here at last. Not that I was waiting.",
                    "Put it there. No, there. Fine.",
                    "Took you long enough. I said no rush, I know, I know."],
        "late": ["Late. Typical.",
                 "In my day, deliveries came on time. By horse.",
                 "Late, and you woke the dog. Wonderful.",
                 "I've been waiting so long my tea went cold."],
        "very_late": ["Very late. I'm not even surprised any more.",
                      "Do you know what time it is? I do. I've been watching the clock.",
                      "Next time I'll fetch it myself."],
        "failed": ["Don't bother. I've cancelled it. Goodnight.",
                   "Too late. Cancelled. Don't ring the bell.",
                   "I've gone to bed. Order cancelled."],
    },
    "unusual": {
        "early": ["Early! The universe is in balance tonight.",
                  "You arrived at exactly the right moment. As it was written."],
        "on_time": ["Exactly on time. Everything is going according to plan...",
                    "Ah, the {cargo}. It's for... a project. Don't ask."],
        "relaxed": ["Thank you. Time is just an idea anyway.",
                    "Splendid. Have you ever noticed how loud the moon is?"],
        "late": ["Late. But what is 'late', really?",
                 "The clocks in this house run backwards, so you're early. Sort of."],
        "very_late": ["So very late. I nearly grew a beard waiting.",
                      "I've counted every streetlight on this road. Twice."],
        "failed": ["The moment has passed. I've cancelled it. Farewell.",
                   "Cancelled. The stars said it wasn't meant to be."],
    },
    "celebrity": {
        "early": ["Early! Now THAT's VIP service.",
                  "Incredible timing. My assistant will sort out a bonus... oh, here it is."],
        "on_time": ["Right on time. Very professional.",
                    "Excellent. You'll go far in this business."],
        "relaxed": ["Thank you. Very professional."],
        "late": ["Late. My people will be talking to your people.",
                 "I'm not used to waiting. I don't like it."],
        "very_late": ["I cancelled two meetings to wait for this. Unacceptable.",
                      "Very late. I won't be using your service again in a hurry."],
        "failed": ["My assistant has cancelled the order. Don't call us.",
                   "Forget it. I've sent my own driver instead."],
    },
}

# Lines only one customer would say, for a good ("good") or bad ("bad") delivery.
CUSTOMER_LINES = {
    "Professor Moth": {
        "good": ["Did you know moths find their way by the moon? You clearly use something better.",
                 "Splendid! My moths have been fluttering with excitement.",
                 "Thank you! Do keep your headlights on - my moths adore them."],
        "bad": ["Late. Even the moths got bored and flew off.",
                "My moths waited by the porch light all evening. Poor dears."]},
    "Count Vladimir": {
        "good": ["Excellent! Do come in... actually, no. You can stay outside.",
                 "At last, my {cargo}. I've been up all night. As always.",
                 "Splendid. I do love a night-time delivery. Daytime is... not for me."],
        "bad": ["I have waited for centuries. Well, it felt like centuries.",
                "Late. Lucky for you, I never sleep at night."]},
    "Zed and Captain Whiskers": {
        "good": ["Captain Whiskers says thank you. He's the one who ordered it, really.",
                 "Captain Whiskers approves. That almost never happens.",
                 "Say thank you, Captain Whiskers! ...He says 'mrrp'."],
        "bad": ["Captain Whiskers is very disappointed in you. Look at his little face.",
                "Captain Whiskers knocked three cups off the table while we waited."]},
    "Astro Steve": {
        "good": ["Houston, we have {cargo}! Great work, mission control.",
                 "Delivery confirmed. Docking complete. Thank you, ground crew!",
                 "One small step for you, one giant treat for me."],
        "bad": ["Mission control, the delivery was delayed. Again.",
                "I've been orbiting this doorstep for ages."]},
    "Madame Zora": {
        "good": ["I saw you coming in my crystal ball. You were driving a little fast.",
                 "Just as the cards foretold! Your future holds... a tip.",
                 "The spirits say you are a very good driver."],
        "bad": ["I foresaw that you would be late. I hoped I was wrong.",
                "My crystal ball showed you at a red light. Many, many red lights."]},
    "DJ Nova": {
        "good": ["This delivery is a total banger. You're on the guest list!",
                 "Perfect timing, like a good beat drop."],
        "bad": ["You missed the beat. Totally off-tempo."]},
    "Mayor Whitfield": {
        "good": ["Splendid service! I shall mention you in my next speech.",
                 "This is exactly the kind of hard work our city needs!"],
        "bad": ["Late? I shall be setting up a committee to look into this."]},
    "Chef Laurent": {
        "good": ["Magnifique! Timing is everything, in cooking and in deliveries.",
                 "Perfect! Now I can finish my masterpiece."],
        "bad": ["Late! My souffle has collapsed. And so has my heart."]},
    "Jett Blaze": {
        "good": ["Rock and roll! You drive like a legend.",
                 "That was fast! Want an autograph? Here - I signed your receipt."],
        "bad": ["Late. Not very rock and roll."]},
    "Ada Quill": {
        "good": ["Wonderful! I'm putting a heroic delivery driver in my next novel.",
                 "Thank you! Now, back to chapter twelve."],
        "bad": ["Late. In my books, the villain always arrives late."]},
}

# When a customer has had a delivery from you before.
RETURNING = {
    "good": ["Oh, it's you again! You were great last time.", "My favourite driver is back!",
             "Hey, I remember you!", "You again! Good - you were quick last time."],
    "bad": ["Oh. It's you again.", "You again... you were late last time.",
            "I remember you. Let's see if you're faster tonight."],
}
PHONE_DOOR = {"gave_up": "*your phone rings: it's the customer*",
              "abandoned": "*you call the customer to say it isn't coming*"}


# ----------------------------------------------------------------------------
# A finished delivery, and the conversation at the door
# ----------------------------------------------------------------------------
# pay: the job's normal pay; bonus: the early bonus; cut: money taken off for
# being late; tip: from the customer; total: what you get in the end.
Result = namedtuple("Result", "job grade time limit pay bonus cut tip gift total "
                              "reputation_change reputation visit reason")


class Conversation:
    """The customer at the door (or on the phone) after a delivery, and the receipt.
    The game waits while it's showing. The words appear a letter at a time."""
    LETTERS_A_SECOND = 48
    DOOR_PAUSE = 0.45            # seconds before they start talking (the door opening)

    def __init__(self, result, door, opener, speech):
        self.result = result
        self.customer = result.job.customer
        self.voice = PERSONALITIES[self.customer.personality].voice    # (for the talking sounds)
        self.phone = result.reason is not None    # a phone call: the delivery failed
        self.door, self.opener, self.speech = door, opener, speech
        self.words = (opener + " " if opener else "") + speech   # everything they say
        self.time = 0.0
        self.letters = 0.0       # how much of what they say is showing
        self.lines = None        # what they say, split into lines that fit the panel

    @property
    def typing(self):
        return self.letters < len(self.words)

    @property
    def talking(self):
        """True while their words are appearing (after the door has opened)."""
        return self.time > self.DOOR_PAUSE and self.typing

    def update(self, dt):
        self.time += dt
        if self.time > self.DOOR_PAUSE:
            self.letters = min(len(self.words), self.letters + dt * self.LETTERS_A_SECOND)

    def press(self):
        """Enter/Space: show all the words at once, or (when they're all showing)
        finish. Returns True when the conversation is over."""
        if self.typing:
            self.letters = len(self.words)
            self.time = max(self.time, self.DOOR_PAUSE)
            return False
        return True

    def draw(self, screen):
        text = fonts()
        result, customer = self.result, self.customer
        personality = PERSONALITIES[customer.personality]
        grade = GRADES[result.grade]
        width, height = screen.get_size()
        panel = pygame.Rect(0, 0, 800, 300)
        panel.midbottom = (width // 2, height - 22)
        glass_panel(screen, panel, 238)
        neon_frame(screen, panel, personality.color, 12)

        # The customer's picture (in a phone screen for a phone call).
        picture = pygame.Rect(panel.left + 24, panel.top + 24, 150, 150)
        mood = mood_for(customer, result.grade, self.typing)
        draw_portrait(screen, picture, customer, mood, self.time, self.phone)
        pygame.draw.rect(screen, personality.color, picture, 2, border_radius=8)

        # The stamp: how it went (it lands once they've finished talking).
        if not self.typing:
            since = self.time - getattr(self, "done_at", self.time)
            if not hasattr(self, "done_at"):
                self.done_at = self.time
            draw_stamp(screen, (picture.centerx, picture.bottom + 50), grade.title, grade.color, since)

        # Who it is.
        x = panel.left + 200
        right = panel.right - 24
        name = text("name", customer.name, (255, 255, 255))
        screen.blit(name, (x, panel.top + 20))
        tag = text("tag", personality.label.upper(), (10, 10, 14))
        pill = tag.get_rect(midleft=(x + name.get_width() + 14, panel.top + 33)).inflate(14, 6)
        pygame.draw.rect(screen, personality.color, pill, border_radius=8)
        screen.blit(tag, tag.get_rect(center=pill.center))
        if result.visit > 1:
            visit = text("small", f"visit {result.visit}", DIM)
            screen.blit(visit, (pill.right + 10, panel.top + 26))
        job = result.job
        if self.phone:
            about = (f"Phone call - the order for the {job.cargo.lower()} is cancelled"
                     if result.reason == "gave_up" else f"Phone call - you abandoned the {job.cargo.lower()}")
        else:
            about = f"{job.cargo} from {job.pickup.name}, delivered to {job.dropoff.name}"
        screen.blit(text("small", about, DIM), (x, panel.top + 52))

        # What they do and say.
        y = panel.top + 78
        screen.blit(text("action", self.door, ACTION), (x, y))
        y += 28
        if self.lines is None:
            self.lines = wrap(text.fonts["speech"], '"' + self.words + '"', right - x)
        shown = int(self.letters) + (1 if self.typing else 2)      # (and the quote marks)
        for line in self.lines[:4]:
            if shown <= 0:
                break
            part = line[:shown]
            shown -= len(line) + 1
            screen.blit(text("speech", part, (255, 255, 255)), (x, y))
            y += 24
        if result.gift and not self.typing:
            screen.blit(text("action", f"*also gives you {result.gift}*", ACTION), (x, y + 2))

        # The receipt: the time and the money on the left, the reputation on the right.
        top = panel.bottom - 94
        middle = x + 330
        pygame.draw.line(screen, (60, 62, 80), (x, top), (right, top), 1)
        if result.limit is None and not self.phone:
            timing = f"Delivered in {clock(result.time)} (no time limit)"
        elif result.reason == "abandoned":
            timing = f"Abandoned after {clock(result.time)}"
        elif result.reason == "gave_up":
            timing = f"Waited {clock(result.time)}  (limit {clock(result.limit)})"
        else:
            timing = f"Time {clock(result.time)}  (limit {clock(result.limit)})"
        screen.blit(text("receipt", timing, TEXT), (x, top + 8))
        if self.phone:
            money = "No pay"
        else:
            money = f"Pay ${result.pay}"
            if result.bonus:
                money += f" + early ${result.bonus}"
            if result.cut:
                money += f" - late ${result.cut}"
            if result.tip:
                money += f" + tip ${result.tip}"
        screen.blit(text("receipt", money, DIM if self.phone else TEXT), (x, top + 31))
        total = text("total", "TOTAL  $0" if self.phone else f"TOTAL  +${result.total}",
                     (255, 120, 110) if self.phone else MONEY)
        screen.blit(total, (x, top + 54))

        change = result.reputation_change
        reputation = text("receipt", f"Reputation {change:+d}  ->  {result.reputation}",
                          (120, 230, 140) if change > 0 else ((255, 130, 110) if change < 0 else TEXT))
        screen.blit(reputation, (middle, top + 8))
        stars = draw_stars(screen, middle, top + 41, result.reputation, 8)
        rank = [r for r in RANKS if result.reputation >= r.lowest][-1]
        screen.blit(text("receipt", rank.name, STAR), (middle + stars + 10, top + 31))

        hint = "Enter: skip" if self.typing else "Enter / Space: continue"
        hint = text("small", hint, DIM)
        screen.blit(hint, hint.get_rect(bottomright=(right, panel.bottom - 12)))


# ----------------------------------------------------------------------------
# Your reputation, and the record of your deliveries
# ----------------------------------------------------------------------------

class Reputation:
    """Your reputation (0 to 100), and everything it remembers: how your
    deliveries went, and which customers you've delivered to before."""

    STATS = ("early", "on_time", "relaxed", "late", "very_late", "failed", "cancelled")

    def __init__(self, value=START_REPUTATION, rng=None):
        self.value = value
        self.rng = rng or random.Random()
        self.stats = {key: 0 for key in self.STATS}
        self.streak = 0            # good deliveries in a row (early, on time or relaxed)
        self.best_streak = 0
        self.customers = {}        # customer name -> {"visits": how many, "last": the last grade}
        self.recent = deque(maxlen=60)     # lines said lately (so they don't come round again soon)
        self.results = 0           # deliveries finished (or failed) since the game started (for the sounds)
        self.last = None           # the last Result
        self.returning = None      # how the customer's last delivery went, if they've had one before

    # --- Ranks ---

    def rank(self):
        return [rank for rank in RANKS if self.value >= rank.lowest][-1]

    def next_rank(self):
        later = [rank for rank in RANKS if rank.lowest > self.value]
        return later[0] if later else None

    def stars(self):
        return self.value / 20

    def offer_count(self):
        return self.rank().jobs

    def change(self, amount):
        """Change the reputation (it stays between 0 and 100). Returns the change made."""
        before = self.value
        self.value = max(0, min(MAX_REPUTATION, self.value + amount))
        return self.value - before

    # --- Choosing jobs ---

    def choose_kind(self, rng, cargo):
        """A kind of job (relaxed, standard, urgent or VIP) from the ones your rank allows."""
        kinds = self.rank().kinds
        weights = []
        for key in kinds:
            weight = KINDS[key].weight
            if key == "urgent" and cargo in HURRIED_CARGO or key == "relaxed" and cargo in UNHURRIED_CARGO:
                weight *= 1.8
            if key == "vip" and self.rank().name == "Legendary":
                weight *= 1.5
            weights.append(weight)
        return rng.choices(kinds, weights)[0]

    def choose_customer(self, rng, kind, taken=()):
        """Who the delivery is for. VIP jobs are for famous customers; unusual
        customers only order from drivers with a good reputation."""
        if kind == "vip":
            groups = ("celebrity",)
        elif self.value >= UNUSUAL_FROM:
            groups = REGULAR + ("unusual",)
        else:
            groups = REGULAR
        names = {customer.name for customer in taken}
        choices = [c for c in CUSTOMERS if c.personality in groups and c.name not in names]
        weights = [1.6 if c.personality == "unusual" else 1.0 for c in choices]
        return rng.choices(choices, weights)[0]

    # --- Finishing jobs ---

    def finish(self, job, elapsed):
        """The package has arrived. Works out the pay and the change in
        reputation, remembers how it went, and returns the Result."""
        grade = grade_for(elapsed, job.time_limit)
        rules = GRADES[grade]
        pay = job.reward
        bonus = round(pay * EARLY_BONUS) if grade == "early" else 0
        cut = pay - round(pay * rules.pay)
        tip = PERSONALITIES[job.customer.personality].tips[grade]
        if job.customer.personality == "unusual" and grade in GOOD_GRADES:
            tip += self.rng.randint(0, 4)       # (they're unpredictable)
        gift = job.customer.gift if grade in GOOD_GRADES else None
        return self.record(job, grade, elapsed, pay, bonus, cut, tip, gift, None)

    def fail(self, job, elapsed, reason):
        """The delivery failed: reason is "gave_up" (the customer cancelled the
        order) or "abandoned" (you cancelled it with the package in the car)."""
        return self.record(job, "failed", elapsed, job.reward, 0, 0, 0, None, reason)

    def cancel(self):
        """You cancelled a job before picking it up. Returns the change in reputation."""
        self.stats["cancelled"] += 1
        return self.change(-CANCEL_PENALTY)

    def record(self, job, grade, elapsed, pay, bonus, cut, tip, gift, reason):
        rules = GRADES[grade]
        change = self.change(round(rules.reputation * KINDS[job.kind].stakes))
        self.stats[grade] += 1
        if grade in GOOD_GRADES:
            self.streak += 1
            self.best_streak = max(self.best_streak, self.streak)
        else:
            self.streak = 0
        memory = self.customers.setdefault(job.customer.name, {"visits": 0, "last": None})
        returning = memory["last"]
        memory["visits"] += 1
        memory["last"] = grade
        total = 0 if grade == "failed" else pay + bonus - cut + tip
        self.results += 1
        self.last = Result(job, grade, elapsed, job.time_limit, pay, bonus, cut, tip, gift, total,
                           change, self.value, memory["visits"], reason)
        self.returning = returning
        return self.last

    # --- What the customer says ---

    def pick(self, lines):
        """One of the lines, avoiding any said recently."""
        fresh = [line for line in lines if line not in self.recent] or list(lines)
        line = self.rng.choice(fresh)
        self.recent.append(line)
        return line

    def conversation(self, result):
        """The customer's side of things, for this result."""
        customer = result.job.customer
        grade = result.grade
        cargo = result.job.cargo.lower()
        if result.reason:
            door = PHONE_DOOR[result.reason]
        else:
            door = self.pick(CUSTOMER_DOOR.get(customer.name, []) + DOOR[customer.personality])
        own = CUSTOMER_LINES.get(customer.name, {}).get("good" if grade in GOOD_GRADES else "bad")
        if own and grade != "failed" and self.rng.random() < 0.6:
            speech = self.pick(own)
        else:
            speech = self.pick(LINES[customer.personality][grade])
        opener = ""
        if self.returning is not None and not result.reason:
            opener = self.pick(RETURNING["good" if self.returning in GOOD_GRADES else "bad"])
        return Conversation(result, door, opener, speech.format(cargo=cargo))

    # --- Saving ---

    def save_data(self):
        return {"value": self.value, "stats": dict(self.stats), "streak": self.streak,
                "best_streak": self.best_streak,
                "customers": {name: dict(memory) for name, memory in self.customers.items()}}

    def load(self, data, whole_number):
        """Load from a save (whole_number checks each number, from main.py).
        Anything missing or broken gets the value a new game would have."""
        if not isinstance(data, dict):
            return
        self.value = min(MAX_REPUTATION, whole_number(data.get("value"), START_REPUTATION))
        stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
        self.stats = {key: whole_number(stats.get(key), 0) for key in self.STATS}
        self.streak = whole_number(data.get("streak"), 0)
        self.best_streak = max(self.streak, whole_number(data.get("best_streak"), 0))
        self.customers = {}
        customers = data.get("customers") if isinstance(data.get("customers"), dict) else {}
        for name, memory in customers.items():
            if name in CUSTOMER_BY_NAME and isinstance(memory, dict):
                last = memory.get("last") if memory.get("last") in GRADES else None
                self.customers[name] = {"visits": whole_number(memory.get("visits"), 0), "last": last}


# ----------------------------------------------------------------------------
# Drawing
# ----------------------------------------------------------------------------
TEXT = (225, 225, 235)
DIM = (150, 150, 168)
ACTION = (190, 175, 215)
MONEY = (120, 230, 140)
STAR = (255, 205, 80)
_fonts = None


def fonts():
    global _fonts
    if _fonts is None:
        def font(size, bold=False):
            return pygame.font.SysFont("consolas,couriernew,arial", size, bold=bold)
        _fonts = TextCache({"name": font(24, True), "tag": font(13, True), "small": font(14),
                            "action": font(16), "speech": font(19), "receipt": font(16),
                            "total": font(22, True), "stamp": font(21, True)})
    return _fonts


def wrap(font, words, width):
    """Split words into lines no wider than width."""
    lines, line = [], ""
    for word in words.split():
        attempt = (line + " " + word).strip()
        if font.size(attempt)[0] <= width or not line:
            line = attempt
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def star_points(cx, cy, radius):
    points = []
    for i in range(10):
        r = radius if i % 2 == 0 else radius * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        points.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return points


def draw_stars(screen, x, cy, reputation, radius=7):
    """Five stars, filled in to show the reputation (20 points a star).
    x is the left edge, cy the middle. Returns the width they take up."""
    filled = reputation / 20
    gap = radius * 2 + 3
    for i in range(5):
        cx = x + radius + i * gap
        points = star_points(cx, cy, radius)
        pygame.draw.polygon(screen, (70, 62, 40), points)
        part = max(0.0, min(1.0, filled - i))
        if part > 0:
            clip = screen.get_clip()
            screen.set_clip(pygame.Rect(cx - radius, cy - radius, math.ceil(radius * 2 * part), radius * 2 + 1)
                            .clip(clip))
            pygame.draw.polygon(screen, STAR, points)
            screen.set_clip(clip)
    return 5 * gap - 3


def draw_stamp(screen, center, words, color, since):
    """A rubber stamp, tilted, that thumps down (big, then quickly its real size)."""
    image = fonts()("stamp", words, color)
    box = pygame.Surface((image.get_width() + 20, image.get_height() + 12), pygame.SRCALPHA)
    pygame.draw.rect(box, color, box.get_rect(), 3, border_radius=6)
    box.blit(image, (10, 6))
    size = 1.0 + 0.5 * max(0.0, 1 - since / 0.15)
    stamp = pygame.transform.rotozoom(box, 8, size)
    screen.blit(stamp, stamp.get_rect(center=center))


def mood_for(customer, grade, talking):
    """The face they're making."""
    mood = GRADES[grade].mood
    if customer.personality == "grumpy":       # grumpy people don't beam
        mood = {"delighted": "happy", "happy": "neutral"}.get(mood, mood)
    if customer.personality == "impatient" and grade in ("on_time", "relaxed"):
        mood = "neutral"
    return mood


def shade(color, amount):
    return tuple(max(0, min(255, int(c * amount))) for c in color)


def draw_portrait(screen, rect, customer, mood, time, phone=False):
    """The customer, standing in their lit doorway (or on a phone screen)."""
    look = customer.look
    clip = screen.get_clip()
    screen.set_clip(rect.clip(clip))
    personality = PERSONALITIES[customer.personality]
    pygame.draw.rect(screen, shade(personality.color, 0.18), rect)
    if phone:
        pygame.draw.rect(screen, (20, 22, 30), rect)
        pygame.draw.rect(screen, (40, 46, 70), rect.inflate(-20, -12), border_radius=10)
    else:
        door = pygame.Rect(0, 0, 96, 140)          # the warm light of the open door behind them
        door.midbottom = (rect.centerx, rect.bottom)
        pygame.draw.rect(screen, (120, 92, 50), door)
        pygame.draw.rect(screen, (170, 130, 70), door.inflate(-16, -16))
    cx, cy, r = rect.centerx, rect.top + 66, 32

    # Behind the head: long hair, a cape's collar.
    hair = look.hair
    if look.style == "long":
        pygame.draw.rect(screen, hair, (cx - r - 4, cy - r + 6, 2 * r + 8, r + 34), border_radius=14)
    if look.extra == "cape":
        pygame.draw.polygon(screen, (120, 20, 30), [(cx - 52, cy + 6), (cx - 18, cy + 30), (cx - 40, cy + 50)])
        pygame.draw.polygon(screen, (120, 20, 30), [(cx + 52, cy + 6), (cx + 18, cy + 30), (cx + 40, cy + 50)])

    # Shoulders and neck.
    pygame.draw.ellipse(screen, look.shirt, (cx - 58, cy + r + 8, 116, 80))
    pygame.draw.rect(screen, shade(look.skin, 0.85), (cx - 10, cy + r - 8, 20, 22))
    if look.extra == "tie":
        pygame.draw.polygon(screen, (180, 40, 50), [(cx - 5, cy + r + 10), (cx + 5, cy + r + 10),
                                                    (cx + 8, cy + r + 44), (cx, cy + r + 52), (cx - 8, cy + r + 44)])
    if look.extra == "scarf":
        pygame.draw.rect(screen, (230, 170, 40), (cx - 24, cy + r + 2, 48, 14), border_radius=6)
        pygame.draw.rect(screen, (230, 170, 40), (cx + 8, cy + r + 10, 12, 34), border_radius=4)

    # The head and face.
    pygame.draw.circle(screen, look.skin, (cx, cy), r)
    draw_hair(screen, look, cx, cy, r)
    draw_face(screen, look, mood, cx, cy, time)
    draw_extra(screen, look, cx, cy, r, time)
    if phone:
        pygame.draw.circle(screen, (90, 230, 140), (rect.right - 22, rect.top + 20), 11)
        pygame.draw.arc(screen, (10, 30, 16), (rect.right - 29, rect.top + 13, 14, 14), 3.4, 5.6, 3)
    screen.set_clip(clip)


def draw_hair(screen, look, cx, cy, r):
    hair, style = look.hair, look.style
    if style == "bald":
        pygame.draw.circle(screen, shade(look.skin, 1.12), (cx - 12, cy - 18), 6)     # a shine
        return
    top = pygame.Rect(cx - r - 2, cy - r - 4, 2 * r + 4, 2 * r)
    clip = screen.get_clip()
    screen.set_clip(pygame.Rect(cx - r - 10, cy - r - 30, 2 * r + 20, r + 16).clip(clip))
    pygame.draw.ellipse(screen, hair, top)                    # the hair over the top of the head
    screen.set_clip(clip)
    if style == "bun":
        pygame.draw.circle(screen, hair, (cx, cy - r - 4), 12)
    elif style == "curly":
        for i in range(9):
            a = math.pi + i * math.pi / 8
            pygame.draw.circle(screen, hair, (cx + math.cos(a) * r, cy - 6 + math.sin(a) * r), 9)
    elif style == "wild":
        for i in range(11):
            a = math.pi * 0.9 + i * math.pi * 1.2 / 10
            pygame.draw.circle(screen, hair, (cx + math.cos(a) * (r + 4), cy - 4 + math.sin(a) * (r + 4)), 11)
    elif style == "spiky":
        for i in range(6):
            x = cx - r + 6 + i * (2 * r - 12) / 5
            pygame.draw.polygon(screen, hair, [(x - 9, cy - r + 8), (x + 2, cy - r - 16), (x + 9, cy - r + 8)])
    elif style == "bob":
        pygame.draw.rect(screen, hair, (cx - r - 4, cy - r + 6, 14, r + 12), border_radius=6)
        pygame.draw.rect(screen, hair, (cx + r - 10, cy - r + 6, 14, r + 12), border_radius=6)
    elif style == "slick":
        pygame.draw.polygon(screen, hair, [(cx - r + 4, cy - 14), (cx, cy - 6), (cx + r - 4, cy - 14),
                                           (cx + r - 4, cy - 24), (cx - r + 4, cy - 24)])


def draw_face(screen, look, mood, cx, cy, time):
    dark = (30, 22, 24)
    blink = (time % 3.7) < 0.12
    for side in (-1, 1):
        ex, ey = cx + side * 12, cy - 2
        if blink:
            pygame.draw.line(screen, dark, (ex - 4, ey), (ex + 4, ey), 2)
        elif mood == "delighted":
            pygame.draw.arc(screen, dark, (ex - 5, ey - 3, 10, 9), 0.2, math.pi - 0.2, 2)    # smiling eyes
        else:
            pygame.draw.circle(screen, dark, (ex, ey), 3)
        # Eyebrows: raised when happy, slanting down to the middle when cross.
        if mood in ("annoyed", "angry"):
            drop = 5 if mood == "angry" else 3
            pygame.draw.line(screen, dark, (ex + side * 7, ey - 12), (ex - side * 5, ey - 12 + drop), 3)
        else:
            lift = 3 if mood == "delighted" else 0
            pygame.draw.line(screen, dark, (ex - 6, ey - 11 - lift), (ex + 6, ey - 11 - lift), 2)
    pygame.draw.line(screen, shade(look.skin, 0.75), (cx, cy + 2), (cx - 2, cy + 9), 2)      # nose
    if mood == "delighted":
        pygame.draw.ellipse(screen, dark, (cx - 11, cy + 12, 22, 12))
        pygame.draw.rect(screen, look.skin, (cx - 11, cy + 10, 22, 7))
    elif mood == "happy":
        pygame.draw.arc(screen, dark, (cx - 11, cy + 6, 22, 14), math.pi + 0.3, 2 * math.pi - 0.3, 2)
    elif mood == "neutral":
        pygame.draw.line(screen, dark, (cx - 8, cy + 17), (cx + 8, cy + 17), 2)
    elif mood == "annoyed":
        pygame.draw.line(screen, dark, (cx - 8, cy + 18), (cx + 8, cy + 16), 2)
    else:
        pygame.draw.arc(screen, dark, (cx - 10, cy + 15, 20, 12), 0.3, math.pi - 0.3, 2)
    if look.extra == "moustache":
        pygame.draw.ellipse(screen, look.hair, (cx - 13, cy + 9, 13, 6))
        pygame.draw.ellipse(screen, look.hair, (cx, cy + 9, 13, 6))


def draw_extra(screen, look, cx, cy, r, time):
    extra = look.extra
    frame = (30, 30, 36)
    if extra == "glasses":
        for side in (-1, 1):
            pygame.draw.circle(screen, frame, (cx + side * 12, cy - 2), 8, 2)
        pygame.draw.line(screen, frame, (cx - 4, cy - 2), (cx + 4, cy - 2), 2)
    elif extra == "sunglasses":
        for side in (-1, 1):
            pygame.draw.rect(screen, (12, 12, 16), (cx + side * 12 - 9, cy - 7, 18, 11), border_radius=4)
        pygame.draw.line(screen, (12, 12, 16), (cx - 4, cy - 3), (cx + 4, cy - 3), 2)
    elif extra == "monocle":
        pygame.draw.circle(screen, (210, 180, 90), (cx + 12, cy - 2), 9, 2)
        pygame.draw.line(screen, (210, 180, 90), (cx + 18, cy + 5), (cx + 26, cy + 40), 1)
    elif extra == "cap":
        pygame.draw.ellipse(screen, (205, 60, 60), (cx - r, cy - r - 6, 2 * r, r))
        pygame.draw.ellipse(screen, (170, 40, 40), (cx - 6, cy - r + 10, r + 22, 10))
    elif extra == "tophat":
        pygame.draw.rect(screen, (20, 20, 26), (cx - 20, cy - r - 34, 40, 34))
        pygame.draw.rect(screen, (150, 30, 40), (cx - 20, cy - r - 10, 40, 6))
        pygame.draw.rect(screen, (20, 20, 26), (cx - 32, cy - r - 4, 64, 8), border_radius=3)
    elif extra == "chef":
        for dx in (-14, 0, 14):
            pygame.draw.circle(screen, (245, 245, 245), (cx + dx, cy - r - 12), 14)
        pygame.draw.rect(screen, (245, 245, 245), (cx - 24, cy - r - 8, 48, 16))
    elif extra in ("headphones", "headset"):
        thick = 5 if extra == "headphones" else 3
        pygame.draw.arc(screen, frame, (cx - r - 4, cy - r - 6, 2 * r + 8, 2 * r + 8), 0.1, math.pi - 0.1, thick)
        for side in (-1, 1):
            size = 10 if extra == "headphones" else 6
            pygame.draw.circle(screen, (200, 60, 200) if extra == "headphones" else frame,
                               (cx + side * (r + 1), cy + 2), size)
        if extra == "headset":
            pygame.draw.line(screen, frame, (cx - r, cy + 4), (cx - 10, cy + 16), 2)
    elif extra == "bow":
        x, y = cx + 18, cy - r + 2
        pygame.draw.polygon(screen, (255, 120, 190), [(x, y), (x - 12, y - 9), (x - 12, y + 9)])
        pygame.draw.polygon(screen, (255, 120, 190), [(x, y), (x + 12, y - 9), (x + 12, y + 9)])
    elif extra == "helmet":
        visor = pygame.Surface((2 * r + 28, 2 * r + 28), pygame.SRCALPHA)
        pygame.draw.circle(visor, (150, 200, 255, 60), (r + 14, r + 14), r + 12)
        screen.blit(visor, (cx - r - 14, cy - r - 14))
        pygame.draw.circle(screen, (235, 235, 240), (cx, cy), r + 13, 5)
    elif extra == "cat":
        x, y = cx + 40, cy + r + 14                   # Captain Whiskers, on Zed's shoulder
        orange = (235, 140, 50)
        pygame.draw.ellipse(screen, orange, (x - 18, y - 2, 36, 22))
        pygame.draw.circle(screen, orange, (x, y - 8), 12)
        for side in (-1, 1):
            pygame.draw.polygon(screen, orange, [(x + side * 11, y - 10), (x + side * 9, y - 24), (x + side * 2, y - 17)])
            pygame.draw.circle(screen, (20, 40, 20), (x + side * 5, y - 9), 2)
        tail = x + 16 + 4 * math.sin(time * 3)
        pygame.draw.line(screen, orange, (x + 14, y + 10), (tail, y - 10), 4)
