import asyncio
import mss
import numpy as np
from bleak import BleakClient


DEVICE_ADDRESS = "16:08:AC:00:08:1A"
CHAR_UUID = "0000fff3-0000-1000-8000-00805f9b34fb"

CAPTURE_FPS = 30          # screen analysis speed
SEND_FPS_LIMIT = 12       # real BLE limit
COLOR_THRESHOLD = 8       # avoids BLE spam
BORDER_PERCENT = 0.06     # border thickness
MIN_ENERGY = 40           # ignores too dark areas

def gamma(v):
    return int((v / 255) ** 2.2 * 255)

def calibrate(r, g, b):
    r = min(255, int(r * 1.20))
    g = min(255, int(g * 1.00))
    b = min(255, int(b * 0.65))
    return gamma(r), gamma(g), gamma(b)

sct = mss.mss()
monitor = sct.monitors[1]

def get_dominant_border_color():
    img = np.array(sct.grab(monitor))
    h, w, _ = img.shape
    b = int(min(h, w) * BORDER_PERCENT)

    borders = [
        img[0:b, :, :3],           # top
        img[h-b:h, :, :3],         # bottom
        img[:, 0:b, :3],           # left
        img[:, w-b:w, :3],         # right
    ]

    best_color = (0, 0, 0)
    best_energy = 0

    for pixels in borders:
        avg = pixels.mean(axis=(0, 1))
        energy = avg.sum()  # brightness

        if energy > best_energy and energy > MIN_ENERGY:
            best_energy = energy
            best_color = avg

    return tuple(map(int, best_color))


def color_changed(r, g, b, pr, pg, pb):
    return (
        abs(r - pr) > COLOR_THRESHOLD or
        abs(g - pg) > COLOR_THRESHOLD or
        abs(b - pb) > COLOR_THRESHOLD
    )


async def send_color(client, r, g, b):
    payload = bytearray([0x7e, 0x00, 0x05, 0x03, b, g, r, 0xef])
    await client.write_gatt_char(CHAR_UUID, payload, response=False)


async def ambilight_loop():
    prev_r, prev_g, prev_b = 0, 0, 0
    last_send = 0.0

    async with BleakClient(DEVICE_ADDRESS) as client:
        print("Connexion BLE établie ✅ (bordure dominante)")

        loop = asyncio.get_event_loop()

        while True:
            try:
                start = loop.time()

                r, g, b = get_dominant_border_color()
                r, g, b = calibrate(r, g, b)

                now = loop.time()

                if (
                    color_changed(r, g, b, prev_r, prev_g, prev_b)
                    and now - last_send >= 1 / SEND_FPS_LIMIT
                ):
                    await send_color(client, r, g, b)
                    prev_r, prev_g, prev_b = r, g, b
                    last_send = now

                elapsed = loop.time() - start
                await asyncio.sleep(max(0, (1 / CAPTURE_FPS) - elapsed))

            except Exception as e:
                print("Erreur :", e)
                await asyncio.sleep(0.5)



if __name__ == "__main__":
    asyncio.run(ambilight_loop())
