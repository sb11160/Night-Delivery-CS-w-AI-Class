"""
Makes every sound and all the radio music for Night Deliveries
==============================================================
No recordings or downloaded sounds are used: every sound in the game is
built here from scratch, with maths. That makes them all original and
royalty-free (free to use and share, nothing to credit). The script writes
WAV files into the sounds/ folder, which the game then plays. You only need
to run it again if you change it:

    python tools/make_sounds.py

How a computer makes sound ("synthesis")
----------------------------------------
A sound is a list of numbers between -1 and 1 ("samples"), 22050 of them
for every second, that tell the speaker how far to push out or pull in.

  * A tone is a wave that repeats: a sine wave, or several added together
    (its "harmonics"), which is what makes a piano sound different from a flute.
  * Noise is random numbers. Filtered noise makes wind, rain, tyres and engines' roar.
  * A filter takes away the high (hissy) or low (boomy) part of a sound.
  * An envelope changes the volume over time: a sharp start, a slow fade...
  * Reverb adds lots of quiet, delayed copies, like echoes off buildings.

Sounds that repeat while you play (the engine, the rain...) are made so
their end joins seamlessly onto their start ("loops").
"""

import math
import os
import random
import struct
import wave

RATE = 22050                     # samples per second
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sounds")
TAU = 2 * math.pi


# ----------------------------------------------------------------------------
# Building blocks
# ----------------------------------------------------------------------------

def silence(seconds):
    return [0.0] * int(seconds * RATE)


def mix_into(target, sound, start=0, volume=1.0, wrap=False):
    """Add a sound into a longer one, starting at sample `start`. With wrap,
    anything past the end comes back round to the start (for loops)."""
    n = len(target)
    for i, value in enumerate(sound):
        j = start + i
        if j >= n:
            if not wrap:
                break
            j %= n
        target[j] += value * volume


def noise(count, rng):
    random_value = rng.random
    return [random_value() * 2 - 1 for _ in range(count)]


def lowpass(samples, cutoff):
    """Keep the low part of a sound (a simple "one-pole" filter). cutoff can
    be a number, or a list with a cutoff for every sample (a filter that moves)."""
    out = []
    y = 0.0
    if isinstance(cutoff, (int, float)):
        a = 1 - math.exp(-TAU * cutoff / RATE)
        for x in samples:
            y += a * (x - y)
            out.append(y)
    else:
        for x, c in zip(samples, cutoff):
            y += (1 - math.exp(-TAU * c / RATE)) * (x - y)
            out.append(y)
    return out


def highpass(samples, cutoff):
    """Keep the high part of a sound: the sound minus its low part."""
    return [x - y for x, y in zip(samples, lowpass(samples, cutoff))]


def bandpass(samples, low, high):
    return lowpass(highpass(samples, low), high)


def resonator(samples, freq, q):
    """A filter that rings at one pitch (a "band-pass biquad"): noise through
    it whistles, like wind round a corner or a squealing tyre. freq can be a
    list (one per sample) to make the pitch move."""
    out = []
    x1 = x2 = y1 = y2 = 0.0
    moving = not isinstance(freq, (int, float))
    f = freq
    b0 = b2 = a1 = a2 = a0 = 0.0
    for i, x in enumerate(samples):
        if moving or i == 0:
            if moving:
                f = freq[i]
            w = TAU * f / RATE
            alpha = math.sin(w) / (2 * q)
            b0, b2 = alpha, -alpha
            a0, a1, a2 = 1 + alpha, -2 * math.cos(w), 1 - alpha
        y = (b0 * x + b2 * x2 - a1 * y1 - a2 * y2) / a0
        x2, x1 = x1, x
        y2, y1 = y1, y
        out.append(y)
    return out


def envelope(count, attack=0.005, release=0.05, hold=None):
    """Volume over time: up over `attack` seconds, then (after `hold`
    seconds, or straight away) down to nothing over `release` seconds."""
    a, r = max(1, int(attack * RATE)), max(1, int(release * RATE))
    h = count - a - r if hold is None else int(hold * RATE)
    out = []
    for i in range(count):
        if i < a:
            out.append(i / a)
        elif i < a + h:
            out.append(1.0)
        else:
            out.append(max(0.0, 1 - (i - a - h) / r))
    return out


def decay(count, seconds):
    """Dies away like a struck bell: halves every `seconds` * 0.69."""
    k = math.exp(-1 / (seconds * RATE))
    out, v = [], 1.0
    for _ in range(count):
        out.append(v)
        v *= k
    return out


def times(a, b):
    return [x * y for x, y in zip(a, b)]


def scale(samples, volume):
    return [x * volume for x in samples]


def normalize(samples, peak=0.85):
    top = max(1e-9, max(abs(x) for x in samples))
    return [x * peak / top for x in samples]


def reverb(samples, mix=0.25, size=1.0, damping=0.4, feedback=0.78, wrap=False):
    """Echoes off the buildings: the classic "Schroeder" reverb. Four
    feedback echoes of slightly different lengths, then two "all-pass"
    filters that smear them into a smooth tail. With wrap, the tail that
    runs past the end is added back onto the start (for loops)."""
    n = len(samples)
    tail = int(RATE * 1.6 * size)
    dry = samples + [0.0] * tail
    wet = [0.0] * len(dry)
    for delay_ms in (29.7, 37.1, 41.1, 43.7):
        d = int(delay_ms * size * RATE / 1000)
        buffer = [0.0] * d
        index, low = 0, 0.0
        for i, x in enumerate(dry):
            out = buffer[index]
            low += (1 - damping) * (out - low)          # echoes lose their highs, like in a real street
            buffer[index] = x + low * feedback
            index = (index + 1) % d
            wet[i] += out
    for delay_ms, gain in ((5.0, 0.7), (1.7, 0.7)):
        d = int(delay_ms * RATE / 1000)
        buffer = [0.0] * d
        index = 0
        for i, x in enumerate(wet):
            delayed = buffer[index]
            y = -gain * x + delayed
            buffer[index] = x + gain * y
            index = (index + 1) % d
            wet[i] = y
    out = [d + w * mix * 0.25 for d, w in zip(dry, wet)]
    if wrap:
        for i in range(tail):
            out[i % n] += out[n + i]
        return out[:n]
    return out


def make_loop(samples, fade=0.25):
    """Make a sound repeat without a click: the last `fade` seconds of an
    extra-long sound are blended into its start."""
    f = int(fade * RATE)
    n = len(samples) - f
    out = samples[:n]
    for i in range(f):
        t = i / f
        out[i] = samples[i] * math.sqrt(t) + samples[n + i] * math.sqrt(1 - t)
    return out


# Tables of one cycle of a wave, for quick oscillators (a "wavetable").
TABLE_SIZE = 4096
_tables = {}


def wavetable(shape, harmonics):
    """One cycle of a saw, square or triangle wave, made from `harmonics`
    sine waves (fewer for high notes, so they don't sound harsh)."""
    key = (shape, harmonics)
    if key not in _tables:
        table = [0.0] * TABLE_SIZE
        for k in range(1, harmonics + 1):
            if shape == "saw":
                amp = 1 / k
            elif shape == "square":
                amp = 1 / k if k % 2 else 0
            else:                                # triangle
                amp = (1 / k ** 2) * (1 if k % 4 == 1 else -1) if k % 2 else 0
            if amp:
                for i in range(TABLE_SIZE):
                    table[i] += amp * math.sin(TAU * k * i / TABLE_SIZE)
        _tables[key] = normalize(table, 1.0)
    return _tables[key]


def oscillator(shape, freq, count, detune=0.0, vibrato=(0.0, 0.0), phase=0.0):
    """A tone `count` samples long. vibrato = (speed in Hz, depth as a fraction)."""
    harmonics = max(1, min(40, int(9000 / max(freq, 20))))
    table = wavetable(shape, harmonics)
    f = freq * (1 + detune)
    step = f * TABLE_SIZE / RATE
    position = phase * TABLE_SIZE
    mask = TABLE_SIZE - 1
    out = []
    if vibrato[1]:
        speed, depth = vibrato
        for i in range(count):
            out.append(table[int(position) & mask])
            position += step * (1 + depth * math.sin(TAU * speed * i / RATE))
    else:
        for _ in range(count):
            out.append(table[int(position) & mask])
            position += step
    return out


def note(midi):
    """The frequency of a note: 69 is the A above middle C (440 Hz), +12 is an octave up."""
    return 440.0 * 2 ** ((midi - 69) / 12)


def save(name, samples, peak=0.85, rms=None):
    """Write a sound to sounds/<name>.wav (16-bit, mono). It's made as loud
    as `peak` allows, or (with rms) to a set average loudness, while never
    going past the loudest a speaker can play."""
    if rms:
        average = math.sqrt(sum(x * x for x in samples) / len(samples)) or 1e-9
        samples = scale(samples, rms / average)
        top = max(abs(x) for x in samples)
        if top > 0.97:
            samples = scale(samples, 0.97 / top)
    else:
        samples = normalize(samples, peak)
    path = os.path.join(FOLDER, name + ".wav")
    with wave.open(path, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples))
    print(f"  {name}.wav  {len(samples) / RATE:5.1f} s")


def circular(filter_function, samples, *args):
    """Filter a loop so that it still joins up: filter it twice in a row
    and keep the second time round (by then the filter has "warmed up" on
    the end of the loop, just as it will be when the loop repeats)."""
    n = len(samples)
    # (a setting that changes over time, like a moving pitch, goes round twice too)
    args = [a + a if isinstance(a, list) and len(a) == n else a for a in args]
    return filter_function(samples + samples, *args)[n:]


def wave_of(count, seconds, *parts):
    """A slow wobble that repeats exactly over the loop: parts are
    (cycles per loop, size) pairs added together."""
    return [1 + sum(size * math.sin(TAU * cycles * i / count) for cycles, size in parts)
            for i in range(count)]


# ----------------------------------------------------------------------------
# The car
# ----------------------------------------------------------------------------

ENGINE_RPMS = (900, 1600, 2400, 3300, 4300, 5400, 6500)   # must match audio.py


def engine_loop(rpm, rng):
    """The engine running steadily at `rpm` (turns of the crankshaft per minute).

    A four-cylinder engine fires twice every turn, so at 900 rpm it makes
    30 thumps a second and at 6500 rpm about 217: that's its pitch. Each
    firing is a little stronger or weaker than the last (real engines are
    never perfectly even), which makes it sound alive rather than like a
    buzzer. On top goes the roar of air rushing through the exhaust: noise
    that pulses with the firings. The game blends these loops together as
    the engine speeds up and slows down.
    """
    fire = rpm / 60 * 2
    cycles = max(8, 2 * round(0.6 * fire))         # an even number of firings, so the loop joins up
    n = round(cycles * RATE / fire)
    fire = cycles * RATE / n
    strength = [1 + rng.uniform(-0.2, 0.2) for _ in range(cycles)]
    harmonics = [(k, 1 / k ** 1.15, rng.uniform(0, TAU)) for k in range(1, 15) if k * fire < 3500]
    rumble = 0.45 * (1 - rpm / 9000)               # the uneven "burble" at half the firing rate (strong at idle)
    out = []
    for i in range(n):
        t = i / RATE
        position = i * cycles / n
        c = int(position)
        fraction = position - c
        am = strength[c % cycles] * (1 - fraction) + strength[(c + 1) % cycles] * fraction
        value = rumble * math.sin(math.pi * fire * t)
        for k, amp, phase in harmonics:
            value += amp * math.sin(TAU * k * fire * t + phase)
        out.append(value * am)
    # The exhaust's roar: noise, puffed out with each firing.
    roar = circular(lowpass, noise(n, rng), 250 + rpm * 0.12)
    for i in range(n):
        pulse = max(0.0, math.sin(TAU * fire * i / RATE)) ** 3
        out[i] += roar[i] * (0.6 + 1.6 * pulse) * (1.2 + rpm / 3000)
    return circular(lowpass, out, 260 + rpm * 0.17)


def road_loop(rng, seconds=4.0):
    """Tyres rolling on asphalt: a deep rumble with a rougher layer on top."""
    n = int(seconds * RATE)
    rumble = circular(lowpass, noise(n, rng), 170)
    grain = circular(bandpass, noise(n, rng), 300, 900)
    wobble = wave_of(n, seconds, (5, 0.15), (3, 0.08))
    return [(r * 3 + g * 0.6) * w for r, g, w in zip(rumble, grain, wobble)]


def wet_road_loop(rng, seconds=4.0):
    """Tyres on a wet road: a soft hiss of spraying water, and little splashes
    (each one rings briefly at its own pitch). It's kept quite dark: a bright,
    even hiss sounds like static rather than water."""
    n = int(seconds * RATE)
    hiss = circular(lowpass, circular(bandpass, noise(n, rng), 700, 3200), 4500)
    swirl = wave_of(n, seconds, (3, 0.25), (7, 0.1))
    out = [h * s for h, s in zip(hiss, swirl)]
    for _ in range(int(seconds * 60)):              # little splashes
        length = int(rng.uniform(0.01, 0.03) * RATE)
        burst = times(noise(length, rng), decay(length, 0.002))
        mix_into(out, resonator(burst, rng.uniform(700, 2400), rng.uniform(2, 4)), rng.randrange(n),
                 rng.uniform(0.6, 1.6), wrap=True)
    return circular(lowpass, out, 6000)


def brake_loop(rng, seconds=1.5):
    """Brakes squealing: a high, wavering whistle with a scratchy edge
    (2350 Hz and a 6 Hz waver both fit a whole number of times in 1.5 s)."""
    n = int(seconds * RATE)
    tone = oscillator("triangle", 2350, n, vibrato=(6.0, 0.006))
    overtone = oscillator("triangle", 4700, n, vibrato=(6.0, 0.006))
    scratch = circular(resonator, noise(n, rng), 2350, 6)
    wobble = wave_of(n, seconds, (9, 0.25), (4, 0.1))
    return [(a + 0.25 * b + 0.12 * c) * w for a, b, c, w in zip(tone, overtone, scratch, wobble)]


def skid_loop(rng, seconds=1.5):
    """Tyres screeching as they slide: rubber squealing against the road."""
    n = int(seconds * RATE)
    pitch = [1250 + 180 * math.sin(TAU * 2 * i / n) + 60 * math.sin(TAU * 5 * i / n) for i in range(n)]
    squeal = circular(resonator, noise(n, rng), pitch, 14)
    whine = oscillator("triangle", 900, n, vibrato=(4.0, 0.03))
    roughness = wave_of(n, seconds, (11, 0.3), (17, 0.15))
    return [(s * 4 + 0.35 * w) * r for s, w, r in zip(squeal, whine, roughness)]


def other_car_loop(rng):
    """Another car going by: its engine and tyres, a little muffled."""
    car = engine_loop(2000, rng)
    n = len(car)
    tyres = circular(lowpass, noise(n, rng), 300)
    return circular(lowpass, [c + t * 2.5 for c, t in zip(car, tyres)], 700)


# ----------------------------------------------------------------------------
# Rain, wind and the city at night
# ----------------------------------------------------------------------------

def raindrops(out, count, rng, loud=1.0, pitch=(1300, 4200)):
    """Lots of tiny, separate taps of raindrops, at random times. Each drop
    is a tiny tap that rings for a moment at its own pitch, like rain on a
    car roof or in a puddle. (Taps of plain noise, as they were at first,
    add up to a crackle that sounds like radio static, not rain.)"""
    n = len(out)
    for _ in range(count):
        length = int(rng.uniform(0.008, 0.02) * RATE)
        tap = times(noise(length, rng), decay(length, rng.uniform(0.0005, 0.0012)))
        drop = resonator(tap, rng.uniform(*pitch), rng.uniform(4, 9))
        mix_into(out, drop, rng.randrange(n), loud * 4 * rng.random() ** 2.5, wrap=True)


def light_rain_loop(rng, seconds=4.0):
    """Light rain: a soft, dark hiss and the patter of separate drops."""
    n = int(seconds * RATE)
    out = scale(circular(lowpass, circular(bandpass, noise(n, rng), 500, 2600), 3500), 0.35)
    raindrops(out, int(seconds * 120), rng)
    return circular(lowpass, circular(highpass, out, 300), 5500)


def heavy_rain_loop(rng, seconds=4.0):
    """Heavy rain: a thick roar of water with drops hammering down, and a
    low rumble of water running everywhere."""
    n = int(seconds * RATE)
    roar = circular(lowpass, circular(bandpass, noise(n, rng), 250, 2200), 3500)
    rumble = circular(lowpass, noise(n, rng), 110)
    swell = wave_of(n, seconds, (2, 0.12), (5, 0.06))
    out = [(r * 1.6 + u * 1.8) * s for r, u, s in zip(roar, rumble, swell)]
    raindrops(out, int(seconds * 450), rng, 1.3, (900, 3600))
    return circular(lowpass, out, 5500)


def wind_loop(rng, seconds=8.0):
    """Wind blowing between the buildings: noise that whistles softly at a
    slowly changing pitch, in gusts."""
    n = int(seconds * RATE)
    pitch = [270 + 110 * math.sin(TAU * i / n) + 50 * math.sin(TAU * 3 * i / n + 1) for i in range(n)]
    whistle = circular(resonator, noise(n, rng), pitch, 2.2)
    rush = circular(lowpass, noise(n, rng), 160)
    gusts = wave_of(n, seconds, (2, 0.35), (5, 0.15))
    return [(w * 1.5 + r * 2.0) * max(0.1, g) for w, r, g in zip(whistle, rush, gusts)]


def city_loop(rng, seconds=8.0):
    """The city's background hum at night: far-off traffic on big roads,
    rising and falling, and a faint electric hum from the streetlights."""
    n = int(seconds * RATE)
    rumble = circular(lowpass, noise(n, rng), 90)
    traffic = circular(bandpass, noise(n, rng), 150, 550)
    swell = wave_of(n, seconds, (1, 0.25), (3, 0.12), (4, 0.08))
    hum = [0.02 * math.sin(TAU * 60 * i / RATE) + 0.01 * math.sin(TAU * 120 * i / RATE) for i in range(n)]
    return [r * 3 + t * 0.9 * s + h for r, t, s, h in zip(rumble, traffic, swell, hum)]


def sweep(freqs, partials):
    """A tone whose pitch follows `freqs` (one frequency per sample).
    partials = [(multiple of the pitch, loudness), ...]."""
    out, phase = [], 0.0
    for f in freqs:
        phase += f / RATE
        out.append(sum(amp * math.sin(TAU * k * phase) for k, amp in partials))
    return out


def far_away(sound, cutoff=1500, echo=0.45, size=1.3):
    """Make a sound seem far away down the streets: duller, with echoes."""
    return reverb(lowpass(sound, cutoff), echo, size)


def siren():
    """A police siren a few streets away, wailing up and down twice."""
    n = int(7 * RATE)
    freqs = [700 + 450 * (0.5 - 0.5 * math.cos(TAU * i / (3.5 * RATE))) for i in range(n)]
    tone = sweep(freqs, [(1, 1.0), (2, 0.45), (3, 0.25), (4, 0.1)])
    return far_away(times(tone, envelope(n, 2.0, 2.5)), 1700, 0.5, 1.4)


def car_horn():
    """Somebody honking twice, a block or two away."""
    n = int(1.3 * RATE)
    tone = [0.0] * n
    for freq in (415.3, 523.3):
        mix_into(tone, oscillator("square", freq, n), volume=0.5)
    shape = [0.0] * n
    for start, length in ((0.0, 0.3), (0.42, 0.62)):
        mix_into(shape, envelope(int(length * RATE), 0.01, 0.06), int(start * RATE))
    return far_away(times(tone, shape), 1400, 0.5, 1.2)


def train_horn():
    """A freight train's horn, far across the city: three notes held together."""
    n = int(4.6 * RATE)
    chord = [0.0] * n
    for freq in (311.1, 370.0, 466.2):
        mix_into(chord, oscillator("saw", freq, n, detune=random.Random(int(freq)).uniform(-0.003, 0.003)), volume=0.4)
    return far_away(times(chord, envelope(n, 0.45, 1.3)), 850, 0.6, 1.6)


def motorbike(rng):
    """A motorbike passing a street away: its pitch drops as it goes by
    (the "Doppler effect"), and it's loudest in the middle."""
    n = int(5 * RATE)
    freqs, loudness = [], []
    for i in range(n):
        t = i / RATE
        freqs.append(92 * (1 + 0.07 * math.tanh((2.5 - t) * 1.4)))
        loudness.append(1 / (1 + ((t - 2.5) / 0.8) ** 2))
    engine = sweep(freqs, [(k, 1 / k) for k in range(1, 9)])
    rasp = lowpass(noise(n, rng), 700)
    sound = [(e + r * 0.8) * a for e, r, a in zip(engine, rasp, loudness)]
    return reverb(lowpass(sound, [500 + 1600 * a for a in loudness]), 0.3)


def thunder(rng):
    """Distant thunder: a crack, then a long rolling rumble."""
    n = int(7 * RATE)
    crack = times(bandpass(noise(int(0.25 * RATE), rng), 200, 3000), decay(int(0.25 * RATE), 0.05))
    rumble = [a + b * 1.5 for a, b in zip(lowpass(noise(n, rng), 140), lowpass(noise(n, rng), 55))]
    rolls = [0.0] * n
    for _ in range(6):                                # the rumble comes in uneven rolls
        start = int(rng.uniform(0.1, 3.5) * RATE)
        mix_into(rolls, times(envelope(int(2.5 * RATE), 0.25, 2.2), [1.0] * int(2.5 * RATE)), start,
                 rng.uniform(0.4, 1.0))
    sound = [r * max(0.05, v) * 4 for r, v in zip(rumble, rolls)]
    mix_into(sound, crack, 0, 0.5)
    return reverb(times(sound, envelope(n, 0.01, 4.5)), 0.4, 1.5)


def clock_bell():
    """The clock tower striking two (it's 2 AM): a big bell, far away. Real
    bells ring with several pitches at once that aren't quite in tune
    with each other, which is what makes them sound like bells."""
    n = int(7 * RATE)
    strike_length = int(4.5 * RATE)
    strike = [0.0] * strike_length
    for ratio, amp, seconds in ((0.5, 0.6, 2.5), (1.0, 1.0, 1.6), (1.19, 0.5, 1.2), (1.5, 0.35, 1.0),
                                (2.0, 0.45, 0.9), (2.51, 0.2, 0.6), (3.0, 0.15, 0.4)):
        mix_into(strike, times(oscillator("triangle", 196 * ratio, strike_length, phase=0.1), decay(strike_length, seconds)), 0, amp)
    sound = [0.0] * n
    for start in (0.0, 2.3):
        mix_into(sound, strike, int(start * RATE))
    return far_away(sound, 2400, 0.5, 1.4)


def bell_tone(freq, seconds=0.6, brightness=0.4):
    """A small, clear bell (for the game's chimes)."""
    n = int(seconds * RATE)
    body = times(oscillator("triangle", freq, n), decay(n, seconds / 3))
    shimmer = times(oscillator("triangle", freq * 2.76, n), decay(n, seconds / 8))
    return [a + brightness * b for a, b in zip(body, shimmer)]


def pickup_chime():
    """Package collected: two quick rising notes."""
    sound = silence(0.7)
    mix_into(sound, bell_tone(note(88)), 0)
    mix_into(sound, bell_tone(note(93)), int(0.09 * RATE))
    return reverb(sound, 0.2, 0.6)


def delivery_chime(rng):
    """Delivered and paid: the "ka-ching" of a till, then a bright run of bells."""
    sound = silence(1.3)
    clunk = times(bandpass(noise(int(0.04 * RATE), rng), 800, 5000), decay(int(0.04 * RATE), 0.01))
    mix_into(sound, clunk, 0, 0.8)
    for i, midi in enumerate((84, 88, 91, 96)):
        mix_into(sound, bell_tone(note(midi), 0.9, 0.6), int((0.05 + i * 0.06) * RATE), 0.8)
    return reverb(sound, 0.25, 0.7)


def upgrade_sound(rng):
    """An upgrade fitted at the garage: the "brrrrt" of an air wrench, then a ding."""
    sound = silence(1.4)
    burst_length = int(0.012 * RATE)
    for i in range(15):                               # the wrench hammering round
        burst = times(bandpass(noise(burst_length, rng), 900, 4500), decay(burst_length, 0.004))
        mix_into(sound, burst, int(i * RATE / 32), 1.0 - i * 0.02)
    mix_into(sound, bell_tone(note(91), 0.9, 0.5), int(0.58 * RATE), 0.8)
    return reverb(sound, 0.2, 0.7)


def thud(rng, low=110, high_end=55, length=0.5, metal=0.0):
    """A bump: a deep thump, and for a real crash, the clank of metal."""
    n = int(length * RATE)
    freqs = [high_end + (low - high_end) * math.exp(-i / (0.03 * RATE)) for i in range(n)]
    body = times(sweep(freqs, [(1, 1.0), (2, 0.3)]), decay(n, 0.09))
    knock = times(lowpass(noise(n, rng), 900), decay(n, 0.03))
    sound = [b + k * 1.2 for b, k in zip(body, knock)]
    if metal:
        for freq, amp in ((523, 1.0), (761, 0.7), (1207, 0.5), (1835, 0.35)):
            mix_into(sound, times(oscillator("triangle", freq, n), decay(n, 0.12)), 0, metal * amp * 0.5)
        mix_into(sound, times(highpass(noise(n, rng), 3000), decay(n, 0.06)), 0, metal * 0.5)
    return reverb(sound, 0.15, 0.6)


def radio_static(rng):
    """The hiss and crackle of tuning the radio between stations."""
    n = int(0.6 * RATE)
    hiss = bandpass(noise(n, rng), 300, 5000)
    crackle = []
    level = 1.0
    for i in range(n):
        if i % 220 == 0:
            level = rng.uniform(0.3, 1.0)
        crackle.append(level)
    whistle = sweep([2200 - 1600 * i / n for i in range(n)], [(1, 1.0)])
    sound = [h * c + 0.08 * w for h, c, w in zip(hiss, crackle, whistle)]
    return times(sound, envelope(n, 0.03, 0.2))


def click():
    """A soft click, for moving round the menus."""
    n = int(0.05 * RATE)
    return times(oscillator("triangle", 1800, n), decay(n, 0.006))


def select_blip():
    """A soft two-note blip for choosing something in a menu."""
    sound = silence(0.3)
    mix_into(sound, bell_tone(880, 0.2, 0.2), 0)
    mix_into(sound, bell_tone(1320, 0.25, 0.2), int(0.06 * RATE))
    return sound


# ----------------------------------------------------------------------------
# Instruments for the radio stations
# ----------------------------------------------------------------------------

_made = {}


def remembered(maker, *args):
    """Each instrument note is only made once (songs repeat lots of notes)."""
    key = (maker.__name__,) + args
    if key not in _made:
        _made[key] = maker(*args)
    return _made[key]


def adsr(count, attack, decay_time, sustain, release):
    """Attack, decay, sustain, release: up fast, settle to `sustain`, fade at the end."""
    a, d, r = int(attack * RATE) or 1, int(decay_time * RATE) or 1, int(release * RATE) or 1
    out = []
    for i in range(count):
        if i < a:
            v = i / a
        elif i < a + d:
            v = 1 - (1 - sustain) * (i - a) / d
        else:
            v = sustain
        if i > count - r:
            v *= (count - i) / r
        out.append(v)
    return out


def kick(seed):
    rng = random.Random(seed)
    n = int(0.4 * RATE)
    freqs = [45 + 90 * math.exp(-i / (0.025 * RATE)) for i in range(n)]
    body = times(sweep(freqs, [(1, 1.0)]), decay(n, 0.12))
    click_sound = times(noise(n, rng), decay(n, 0.002))
    return [b + c * 0.3 for b, c in zip(body, click_sound)]


def snare(seed, length=0.3, ring=0.09):
    rng = random.Random(seed)
    n = int(length * RATE)
    rattle = times(highpass(noise(n, rng), 1200), decay(n, ring))
    body = times(oscillator("triangle", 190, n), decay(n, 0.05))
    return [r + b * 0.6 for r, b in zip(rattle, body)]


def hat(seed, open_hat=False):
    rng = random.Random(seed)
    n = int((0.25 if open_hat else 0.06) * RATE)
    return times(highpass(noise(n, rng), 6500), decay(n, 0.09 if open_hat else 0.015))


def ride(seed):
    rng = random.Random(seed)
    n = int(0.9 * RATE)
    sound = times(highpass(noise(n, rng), 5000), decay(n, 0.25))
    for freq, amp in ((3150, 0.5), (4320, 0.35), (5180, 0.25)):
        mix_into(sound, times(oscillator("triangle", freq, n), decay(n, 0.35)), 0, amp * 0.3)
    return sound


def brush(seed):
    rng = random.Random(seed)
    n = int(0.22 * RATE)
    return times(bandpass(noise(n, rng), 1500, 6000), envelope(n, 0.04, 0.16))


def synth_bass(freq, seconds):
    n = int(seconds * RATE)
    tone = oscillator("saw", freq, n)
    cutoff = [300 + 1200 * math.exp(-i / (0.06 * RATE)) for i in range(n)]
    return times(lowpass(tone, cutoff), adsr(n, 0.005, 0.1, 0.7, 0.04))


def sub_bass(freq, seconds):
    n = int(seconds * RATE)
    return times(oscillator("triangle", freq, n), adsr(n, 0.02, 0.3, 0.6, 0.15))


def upright_bass(freq, seconds):
    n = int(seconds * RATE)
    tone = [a + 0.3 * b for a, b in zip(oscillator("triangle", freq, n), oscillator("saw", freq, n))]
    return times(lowpass(tone, 900), [d * e for d, e in zip(decay(n, 0.45), envelope(n, 0.006, 0.08))])


def pluck(freq, seconds):
    n = int(seconds * RATE)
    return times(lowpass(oscillator("square", freq, n), 2800), decay(n, 0.07))


def pad(freq, seconds, attack=0.5, release=0.8, brightness=1300):
    n = int((seconds + release) * RATE)
    tone = [a + b for a, b in zip(oscillator("saw", freq, n, -0.004), oscillator("saw", freq, n, 0.004))]
    return times(lowpass(tone, brightness), envelope(n, attack, release, hold=seconds - attack))


def lead(freq, seconds):
    n = int(seconds * RATE)
    return times(lowpass(oscillator("saw", freq, n, vibrato=(5.0, 0.005)), 2400), adsr(n, 0.02, 0.2, 0.7, 0.1))


def electric_piano(freq, seconds):
    """A soft electric piano: a mellow tone with a little bell-like "tine" at the start, and a slow wobble."""
    n = int(seconds * RATE)
    body = oscillator("triangle", freq, n)
    tine = times(oscillator("triangle", freq * 7, n), decay(n, 0.02))
    tremolo = [1 + 0.15 * math.sin(TAU * 4.5 * i / RATE) for i in range(n)]
    shape = [d * e for d, e in zip(decay(n, seconds * 0.6), envelope(n, 0.004, 0.15))]
    return [(b + 0.25 * t) * w * s for b, t, w, s in zip(body, tine, tremolo, shape)]


def piano(freq, seconds):
    """A piano note: many harmonics, the high ones dying away first."""
    n = int(seconds * RATE)
    sound = [0.0] * n
    for k in range(1, 7):
        if freq * k < 8000:
            mix_into(sound, times(oscillator("triangle", freq * k, n), decay(n, 0.9 / k)), 0, 1 / k)
    return times(sound, envelope(n, 0.003, 0.1))


def vibes(freq, seconds):
    """A vibraphone: a pure, ringing tone that wobbles in volume."""
    n = int(seconds * RATE)
    tremolo = [1 + 0.3 * math.sin(TAU * 5.5 * i / RATE) for i in range(n)]
    return times(times(oscillator("triangle", freq, n), decay(n, 0.9)), tremolo)


def crackle(count, seed):
    """The crackle and hiss of an old vinyl record."""
    rng = random.Random(seed)
    sound = scale(bandpass(noise(count, rng), 1000, 6000), 0.04)
    for _ in range(int(count / RATE * 14)):
        pop = times(noise(40, rng), decay(40, 0.0008))
        mix_into(sound, pop, rng.randrange(count), rng.uniform(0.1, 0.5), wrap=True)
    return sound


class Track:
    """A piece of music: sounds placed at bars and beats, mixed together.
    Notes that run past the end wrap round to the start, so it loops."""

    def __init__(self, bpm, bars, swing=0.0):
        self.beat = 60 / bpm
        self.length = int(bars * 4 * self.beat * RATE)
        self.mix = [0.0] * self.length
        self.swing = swing            # how late the off-beats are pushed, for a swing feel

    def at(self, bar, beat):
        whole = int(beat)
        part = beat - whole
        if self.swing and abs(part - 0.5) < 1e-9:
            part = 0.5 + self.swing / 2
        return int((bar * 4 + whole + part) * self.beat * RATE)

    def play(self, sound, bar, beat, volume=1.0):
        mix_into(self.mix, sound, self.at(bar, beat) % self.length, volume, wrap=True)

    def finish(self, echo=0.25, size=1.0, low=70, high=7500):
        """Reverb, then the slightly narrow sound of a car radio."""
        sound = reverb(self.mix, echo, size, wrap=True)
        return circular(bandpass, sound, low, high)


def chord_notes(root, kind):
    shapes = {"minor": (0, 3, 7), "major": (0, 4, 7)}
    return [root + step for step in shapes[kind]]


# ----------------------------------------------------------------------------
# The four radio stations
# ----------------------------------------------------------------------------

def midnight_fm(rng):
    """88.1 Midnight FM: synthwave. A driving bass, sparkling arpeggios,
    big gated drums and a lead melody, in A minor."""
    rng = random.Random(81)
    track = Track(100, 16)
    chords = [(57, "minor"), (53, "major"), (60, "major"), (55, "major")] * 2 + \
             [(53, "major"), (55, "major"), (52, "minor"), (57, "minor"),
              (53, "major"), (55, "major"), (57, "minor"), (52, "major")]
    scale_notes = [69, 72, 74, 76, 79, 81, 84]          # A minor pentatonic
    melody_note = 3
    for bar, (root, kind) in enumerate(chords):
        notes = chord_notes(root, kind)
        second_half = bar >= 8
        for n in notes:
            track.play(remembered(pad, note(n), 2.4, 0.4, 0.6, 1300), bar, 0, 0.18)
        bass = root - 12 if root - 12 >= 40 else root
        for eighth in range(8):
            jump = 12 if eighth == 7 else 0
            track.play(remembered(synth_bass, note(bass + jump), 0.27), bar, eighth / 2, 0.55)
        if bar >= 4:                                     # the arpeggio joins after four bars
            pattern = [notes[0] + 12, notes[1] + 12, notes[2] + 12, notes[0] + 24]
            pattern += pattern[2:0:-1]
            for sixteenth in range(16):
                track.play(remembered(pluck, note(pattern[sixteenth % len(pattern)]), 0.18), bar,
                           sixteenth / 4, 0.16)
        for beat in range(4):
            if beat % 2 == 0 or second_half:
                track.play(remembered(kick, 1), bar, beat, 0.9)
            if beat % 2 == 1:
                track.play(remembered(snare, 2, 0.35, 0.12), bar, beat, 0.55)
            track.play(remembered(hat, 3), bar, beat + 0.5, 0.22)
            if second_half and beat == 3:
                track.play(remembered(hat, 4, True), bar, beat + 0.5, 0.18)
        if second_half:                                  # a simple melody, wandering up and down the scale
            for beat in (0, 1, 1.5, 2, 3):
                melody_note = max(0, min(len(scale_notes) - 1, melody_note + rng.choice((-2, -1, -1, 0, 1, 1, 2))))
                length = 0.6 if beat in (1, 1.5) else 1.1
                track.play(remembered(lead, note(scale_notes[melody_note]), length), bar, beat, 0.2)
    return track.finish(0.3, 1.1)


def lofi_lane(rng):
    """94.5 Lo-Fi Lane: slow, lazy lo-fi beats. Soft jazzy chords on an
    electric piano, a round bass, laid-back drums and vinyl crackle."""
    rng = random.Random(94)
    track = Track(78, 8, swing=0.3)
    chords = [(38, [53, 57, 60, 64]), (31, [53, 59, 64, 69]), (36, [52, 55, 59, 62]), (33, [55, 61, 64, 70])] * 2
    pentatonic = [74, 77, 79, 81, 84, 86]
    for bar, (bass, voicing) in enumerate(chords):
        for n in voicing:
            track.play(remembered(electric_piano, note(n), 2.2), bar, 0, 0.17)
            track.play(remembered(electric_piano, note(n), 0.9), bar, 2.5, 0.08)
        track.play(remembered(sub_bass, note(bass + 12), 1.3), bar, 0, 0.55)
        track.play(remembered(sub_bass, note(bass + 19), 0.5), bar, 2.5, 0.4)
        track.play(remembered(kick, 5), bar, 0, 0.8)
        track.play(remembered(kick, 5), bar, 2.5, 0.6)
        track.play(remembered(snare, 6, 0.3, 0.07), bar, 1.06, 0.4)     # a fraction late: laid back
        track.play(remembered(snare, 6, 0.3, 0.07), bar, 3.06, 0.4)
        for eighth in range(8):
            track.play(remembered(hat, 7), bar, eighth / 2, rng.uniform(0.1, 0.22))
        if bar >= 4:
            for beat in (0.5, 1.5, 3):
                if rng.random() < 0.6:
                    track.play(remembered(vibes, note(rng.choice(pentatonic)), 1.2), bar, beat, 0.12)
    mix_into(track.mix, crackle(track.length, 9), 0, 1.0)
    return circular(lowpass, track.finish(0.25, 1.0), 4200)


def velvet_jazz(rng):
    """101.3 Velvet Jazz: a late-night jazz blues in F. A walking bass,
    piano chords, a vibraphone tune and brushes on the drums, with swing."""
    rng = random.Random(101)
    track = Track(112, 12, swing=0.34)
    bars = [(41, "F7"), (46, "Bb7"), (41, "F7"), (41, "F7"), (46, "Bb7"), (46, "Bb7"),
            (41, "F7"), (38, "D7"), (43, "Gm7"), (48, "C7"), (41, "F7"), (48, "C7")]
    voicings = {"F7": [57, 63, 67], "Bb7": [62, 68, 72], "D7": [54, 60, 64], "Gm7": [58, 65, 69], "C7": [52, 58, 62]}
    thirds = {"F7": 4, "Bb7": 4, "D7": 4, "Gm7": 3, "C7": 4}
    blues = [65, 68, 70, 71, 72, 75, 77, 80]
    melody = 2
    for bar, (root, name) in enumerate(bars):
        next_root = bars[(bar + 1) % len(bars)][0]
        walk = [root, root + thirds[name], root + 7, next_root + rng.choice((-1, 1))]
        for beat, n in enumerate(walk):
            track.play(remembered(upright_bass, note(n), 0.55), bar, beat, 0.6)
        hits = (0, 1.5) if bar % 2 == 0 else (1.5, 3.5)
        for beat in hits:
            for n in voicings[name]:
                track.play(remembered(piano, note(n), 0.8), bar, beat, 0.11)
        for beat in (0, 1, 1.5, 2, 3, 3.5):            # the ride cymbal's "ding, ding-a-ding"
            track.play(remembered(ride, 11), bar, beat, 0.12 if beat % 1 else 0.17)
        for beat in (1, 3):
            track.play(remembered(brush, 12), bar, beat, 0.3)
            track.play(remembered(hat, 13), bar, beat, 0.12)
        for beat in (0, 0.5, 1.5, 2, 2.5, 3.5):         # the tune: a bluesy phrase, with rests
            if rng.random() < 0.65:
                melody = max(0, min(len(blues) - 1, melody + rng.choice((-2, -1, 1, 1, 2))))
                track.play(remembered(vibes, note(blues[melody]), 0.9), bar, beat, 0.15)
    return track.finish(0.3, 1.0, 70, 7000)


def night_drift(rng):
    """106.9 Night Drift: calm ambient music. Slow, overlapping chords that
    swell and fade, a low hum underneath, and a few soft bells, far away."""
    rng = random.Random(106)
    track = Track(60, 8)
    chords = [[48, 55, 59, 64], [45, 52, 60, 64, 67], [41, 53, 57, 64, 69], [43, 50, 55, 59, 62]]
    bells = [72, 74, 76, 79, 81, 84, 86, 88]
    for index, chord in enumerate(chords):
        bar = index * 2
        for n in chord:
            track.play(remembered(pad, note(n), 8.5, 2.5, 3.0, 900), bar, 0, 0.15)
        track.play(remembered(sub_bass, note(chord[0] - 12), 8.0), bar, 0, 0.25)
        for half in range(4):
            if rng.random() < 0.55:
                track.play(remembered(bell_tone, note(rng.choice(bells)), 3.0, 0.3), bar + half // 2,
                           (half % 2) * 2 + rng.choice((0, 1)), 0.1)
    return track.finish(0.55, 1.6, 60, 6500)


STATIONS = [("radio_midnight_fm", midnight_fm), ("radio_lofi_lane", lofi_lane),
            ("radio_velvet_jazz", velvet_jazz), ("radio_night_drift", night_drift)]


def save_loop(name, samples):
    """Loops and background sounds are all saved at the same loudness, so the
    game's volume levels mean the same thing for each of them."""
    save(name, samples, rms=0.2)


def main():
    os.makedirs(FOLDER, exist_ok=True)
    rng = random.Random(2026)
    print("The car:")
    for rpm in ENGINE_RPMS:
        save_loop(f"engine_{rpm}", engine_loop(rpm, rng))
    save_loop("road", road_loop(rng))
    save_loop("wet_road", wet_road_loop(rng))
    save_loop("brakes", brake_loop(rng))
    save_loop("skid", skid_loop(rng))
    save_loop("other_car", other_car_loop(rng))
    print("Rain, wind and the city:")
    save_loop("rain_light", light_rain_loop(rng))
    save_loop("rain_heavy", heavy_rain_loop(rng))
    save_loop("wind", wind_loop(rng))
    save_loop("city", city_loop(rng))
    print("Now and then:")
    save("siren", siren())
    save("horn", car_horn())
    save("train", train_horn())
    save("motorbike", motorbike(rng))
    save("thunder", thunder(rng))
    save("clock", clock_bell())
    print("The game:")
    save("pickup", pickup_chime())
    save("delivered", delivery_chime(rng))
    save("upgrade", upgrade_sound(rng))
    save("bump", thud(rng))
    save("crash", thud(rng, 95, 40, 1.0, metal=1.0))
    save("static", radio_static(rng))
    save("click", click())
    save("select", select_blip())
    print("The radio:")
    for name, maker in STATIONS:
        save(name, maker(rng), rms=0.16)
    print("Fuel:")
    save("fuel_warning", fuel_warning())
    save_loop("fuel_pump", fuel_pump_loop())
    save("fuel_done", fuel_done())
    save("tow", tow_truck())
    print("Customers and deadlines:")
    for name, pitch in VOICES:
        for number, vowel in enumerate(("ah", "oh", "ee"), start=1):
            save(f"voice_{name}{number}", voice_blip(pitch, vowel))
    save("tick", clock_tick())
    save("bonus", bonus_sparkle())
    save("late", late_sound())
    save("failed", hang_up())


# ----------------------------------------------------------------------------
# Fuel (each has its own random numbers, so the sounds above don't change)
# ----------------------------------------------------------------------------

def fuel_warning():
    """The dashboard's low-fuel chime: two soft bongs, high then low."""
    sound = silence(1.2)
    mix_into(sound, bell_tone(1046.5, 0.7, 0.25), 0)
    mix_into(sound, bell_tone(784.0, 0.9, 0.25), int(0.28 * RATE))
    return reverb(sound, 0.15, 0.5)


def fuel_pump_loop(seconds=2.0):
    """A pump running: an electric motor's hum (100 Hz: a whole number of
    waves in 2 seconds, so the loop joins up) and fuel gurgling down the hose."""
    rng = random.Random(11)
    n = int(seconds * RATE)
    hum = [0.0] * n
    for k, amp in ((1, 1.0), (2, 0.5), (3, 0.25), (5, 0.1)):
        mix_into(hum, oscillator("triangle", 100 * k, n), 0, amp)
    gurgle = circular(bandpass, noise(n, rng), 300, 1500)
    bubbles = wave_of(n, seconds, (7, 0.5), (13, 0.3), (23, 0.2))
    return [h * 0.25 + g * 2.5 * max(0.1, b) for h, g, b in zip(hum, gurgle, bubbles)]


def fuel_done():
    """The nozzle clicks off and goes back on the pump: a click, then a clunk."""
    rng = random.Random(12)
    sound = silence(1.2)
    length = int(0.02 * RATE)
    mix_into(sound, times(highpass(noise(length, rng), 2000), decay(length, 0.003)), 0, 0.8)
    mix_into(sound, thud(rng, 160, 80, 0.4, metal=0.5), int(0.25 * RATE), 0.9)
    return sound


def tow_truck():
    """The tow truck: a big diesel engine revving up, the rattle of the
    winch chain, and a quick toot of the horn."""
    rng = random.Random(13)
    n = int(2.6 * RATE)
    freqs = [38 + 10 * min(1.0, i / (1.2 * RATE)) for i in range(n)]
    diesel = sweep(freqs, [(k, 1 / k) for k in range(1, 10)])
    knock = lowpass(noise(n, rng), 400)
    sound = [(d + k * 0.8) * s for d, k, s in zip(diesel, knock, envelope(n, 0.5, 1.0))]
    for _ in range(24):                               # the chain clinking
        ping = times(oscillator("triangle", rng.uniform(2500, 4200), 600), decay(600, 0.01))
        mix_into(sound, ping, int(rng.uniform(0.3, 1.6) * RATE), rng.uniform(0.1, 0.3))
    toot_length = int(0.3 * RATE)
    toot = [a + b for a, b in zip(oscillator("square", 349, toot_length), oscillator("square", 440, toot_length))]
    mix_into(sound, lowpass(times(toot, envelope(toot_length, 0.01, 0.05)), 1500), int(1.9 * RATE), 0.6)
    return reverb(sound, 0.2, 0.8)


# ----------------------------------------------------------------------------
# Customers and deadlines
# ----------------------------------------------------------------------------

VOICES = [("low", 115), ("mid", 175), ("high", 265)]    # (name, pitch in Hz)
# The two loudest pitches ("formants") of the mouth for each vowel sound.
VOWELS = {"ah": (750, 1200), "oh": (480, 850), "ee": (330, 2200)}


def voice_blip(pitch, vowel):
    """One "syllable" of a customer talking, like the babble in cartoon games:
    a buzzing voice (a saw wave, with the pitch falling a little) shaped by
    the mouth (two resonators at the vowel's formants)."""
    n = int(0.085 * RATE)
    buzz = sweep([pitch * (1.06 - 0.12 * i / n) for i in range(n)], [(k, 1 / k) for k in range(1, 30)])
    low, high = VOWELS[vowel]
    sound = [a + 0.6 * b for a, b in zip(resonator(buzz, low, 4), resonator(buzz, high, 6))]
    return times(sound, envelope(n, 0.01, 0.045))


def clock_tick():
    """A wooden "tock" for the last seconds of a deadline."""
    rng = random.Random(21)
    n = int(0.12 * RATE)
    knock = times(noise(n, rng), decay(n, 0.004))
    body = resonator(knock, 1650, 9)
    return [b + 0.4 * s for b, s in zip(body, resonator(knock, 3300, 12))]


def bonus_sparkle():
    """An early delivery: coins and a quick sparkle of high bells."""
    rng = random.Random(22)
    sound = silence(1.1)
    for i, midi in enumerate((91, 95, 98, 103, 107)):
        mix_into(sound, bell_tone(note(midi), 0.5, 0.7), int(i * 0.045 * RATE), 0.55)
    for _ in range(6):                                  # coins clinking
        start = int(rng.uniform(0.0, 0.25) * RATE)
        ping = times(oscillator("triangle", rng.uniform(3800, 5200), 900), decay(900, 0.012))
        mix_into(sound, ping, start, rng.uniform(0.15, 0.3))
    return reverb(sound, 0.25, 0.7)


def late_sound():
    """A late delivery: a slow, sad "wah-wah" of two falling notes."""
    sound = silence(1.3)
    for start, midi in ((0.0, 62), (0.38, 58)):
        n = int(0.55 * RATE)
        freq = note(midi)
        tone = sweep([freq * (1 - 0.03 * i / n) for i in range(n)], [(1, 1.0), (2, 0.4), (3, 0.2)])
        wah = lowpass(tone, [500 + 900 * math.sin(math.pi * i / n) for i in range(n)])
        mix_into(sound, times(wah, envelope(n, 0.03, 0.25)), int(start * RATE), 0.8)
    return reverb(sound, 0.15, 0.6)


def hang_up():
    """A failed delivery: the customer hangs up - a click, then the busy tone."""
    rng = random.Random(23)
    sound = silence(1.5)
    length = int(0.025 * RATE)
    mix_into(sound, times(bandpass(noise(length, rng), 400, 3000), decay(length, 0.005)), 0, 0.7)
    beep = int(0.22 * RATE)
    for k in range(3):
        tone = [a + b for a, b in zip(oscillator("triangle", 480, beep), oscillator("triangle", 620, beep))]
        mix_into(sound, times(lowpass(tone, 2500), envelope(beep, 0.005, 0.01)), int((0.2 + k * 0.44) * RATE), 0.5)
    return sound


if __name__ == "__main__":
    main()
