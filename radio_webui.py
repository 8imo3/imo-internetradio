from flask import Flask, render_template_string, request, redirect, url_for
import subprocess
import threading
import time
import logging
import os
import RPi.GPIO as GPIO
import random
from oled_display import OledDisplay

# 📂 Alkalmazás home mappa
APP_HOME = "/home/imo/git"
# Zenekönyvtár
MUSIC_DIR = "/home/imo/zene"

# 📂 Log könyvtár
LOG_DIR = os.path.join(APP_HOME, "log")
os.makedirs(LOG_DIR, exist_ok=True)

# 📄 Log fájl elérési út
LOG_FILE = os.path.join(LOG_DIR, "radio_buttons.log")

# 🔧 Logging beállítás
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    filemode="a"
)

oled = OledDisplay()
app = Flask(__name__)

# 🔗 Csatornalista
channels = {
    "Petofi Radio": "https://icast.connectmedia.hu/4738/mr2.mp3",
    "Retro Radio": "https://icast.connectmedia.hu/5001/live.mp3",
    "BDPST Rock": "https://bdpstrock.hu/live_320.mp3",
    "Radio 1": "https://icast.connectmedia.hu/5201/live.mp3",
    "Radio Szarvas": "http://91.82.85.44:1630/radioszarvas.mp3",
    "Danko Radio": "https://mr-stream.connectmedia.hu/4748/mr7.mp3",
    "Best FM": "http://stream.webthings.hu:8000/fm95-x-128.mp3",
    "Szakcsi Radio": "https://mr-stream.connectmedia.hu/4691/mr9.mp3",
    "Aktiv Radio": "http://aktivradio.hu:8000/aktiv.mp3",
    "Juventus Radio": "http://s2.audiostream.hu:8080/juventus_192k",
    "Roxy Radio": "https://s2.audiostream.hu/roxy_192k",
    "Chrismas FM": "https://stream1.christmasfm.hu/live.mp3",
    "Local Music": "LOCAL_FILE"
}

# 📦 Globális változók
current_channel = "Juventus Radio"  # alapértelmezett csatorna
player_process = None
player_lock = threading.Lock()
volume_level = 32768  # érték: 0–32768
DEFAULT_STREAM = "http://s2.audiostream.hu:8080/juventus_192k"

def wifi_is_connected():
    try:
        # Ellenőrizzük, hogy a wlan0 interfész UP állapotban van-e és van-e IPv4 címe
        result = subprocess.run(['ip', '-4', 'addr', 'show', 'wlan0'], capture_output=True, text=True)
        return 'inet ' in result.stdout
    except Exception as e:
        logging.error(f"WiFi ellenőrzési hiba: {e}")
        return False

# ▶️ Lejátszó indítása hangerővel
def start_player(url, retries=5):
    global player_process
    if url == "LOCAL_FILE":
        try:
            songs = [f for f in os.listdir(MUSIC_DIR) if f.endswith(('.mp3', '.MP3'))]
            if songs:
                random_song = random.choice(songs)
                url = os.path.join(MUSIC_DIR, random_song)
                logging.info(f"Helyi zene kiválasztva: {random_song}")
            else:
                logging.error("Nincs mp3 fájl a mappában!")
                return False
        except Exception as e:
            logging.error(f"Hiba a mappabeolvasásnál: {e}")
            return False

    attempt = 0
    while attempt < retries:
        try:
            with player_lock:
                if player_process:
                    player_process.terminate()
                    player_process.wait()
                player_process = subprocess.Popen(["mpg123", "-b", "2048", "--reconnect", "-f", str(volume_level), url])
            return True
        except Exception as e:
            logging.error(f"Lejátszó indítási hiba: {e}")
            attempt += 1
            time.sleep(2)
    return False

# ⏹️ Lejátszó leállítása
def stop_player():
    global player_process
    with player_lock:
        if player_process:
            player_process.terminate()
            player_process.wait()
            player_process = None

def change_volume(direction):
    global volume_level
    if direction == "up":
        volume_level = min(volume_level + 2000, 32768)
    elif direction == "down":
        volume_level = max(volume_level - 2000, 0)

    percent = int(volume_level * 100 / 32768)
    subprocess.run(["amixer", "set", "PCM", f"{percent}%"], check=False)

    if current_channel:
        start_player(channels[current_channel])

def get_volume():
    return int(volume_level * 100 / 32768)

# 🌐 Főoldal
@app.route("/")
def index():
    vol = get_volume()
    return render_template_string("""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Imó Internet Rádió</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: sans-serif; background: #222; color: #fff; text-align: center; padding: 1rem; font-size: 1.5rem; }
        h1 { font-size: 2.2rem; margin-bottom: 1rem; }
        select, button { font-size: 1.2rem; padding: 0.6rem 1.2rem; border-radius: 10px; border: none; }
        select { min-width: 60%; }
        button { background-color: #0af; color: white; cursor: pointer; }
        button:hover { background-color: #08c; }
        form { margin: 1rem 0; }
        .channel-row { display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
        @media(min-width: 500px) { .channel-row { flex-direction: row; justify-content: center; } }
        .vol-control { display: flex; justify-content: center; align-items: center; gap: 1rem; margin-top: 1rem; }
        .vol-control span { font-size: 1.5rem; min-width: 60px; }
    </style>
</head>
<body>
    <h1>Imó Internet Rádió</h1>
    <form method="post" action="/play" class="channel-row">
        <label for="channel">Jelenlegi csatorna:</label>
        <select id="channel" name="channel">
            {% for name in channels %}
                <option value="{{ name }}" {% if name == current %}selected{% endif %}>{{ name }}</option>
            {% endfor %}
        </select>
        <button type="submit">Lejátszás</button>
    </form>
    <form method="post" action="/stop" style="display: inline;">
        <button type="submit">Stop</button>
    </form>
    <form method="post" action="/next" style="display: inline; margin-left: 10px;">
        <button type="submit">Következő csatorna</button>
    </form>
    <h3>Hangerő</h3>
    <form method="post" action="/volume" class="vol-control">
        <button type="submit" name="dir" value="down">-</button>
        <span>{{ vol }}%</span>
        <button type="submit" name="dir" value="up">+</button>
    </form>
</body>
</html>
""", channels=channels.keys(), current=current_channel or "Nincs lejátszva", vol=vol)

# ▶️ Lejátszás csatorna szerint
@app.route("/play", methods=["POST"])
def play():
    global current_channel
    channel_name = request.form.get("channel")
    if channel_name in channels:
        success = start_player(channels[channel_name])
        current_channel = channel_name
        is_playing = (player_process is not None)
        if success:
            oled.display_status(current_channel, is_playing)
        else:
            oled.display_error("Playback Error")
    return redirect(url_for("index"))

# ⏹️ Stop gomb
@app.route("/stop", methods=["POST"])
def stop():
    stop_player()
    is_playing = (player_process is not None)
    oled.display_status(current_channel, is_playing)
    return redirect(url_for("index"))

# 🔀 Következő csatorna
@app.route("/next", methods=["POST"])
def next_channel():
    global current_channel
    names = list(channels.keys())
    if current_channel and current_channel in names:
        idx = names.index(current_channel)
        next_idx = (idx + 1) % len(names)
    else:
        next_idx = 0
    current_channel = names[next_idx]
    start_player(channels[current_channel])
    is_playing = (player_process is not None)
    oled.display_status(current_channel, is_playing)
    return redirect(url_for("index"))

# 🔊 Volume +/- route
@app.route("/volume", methods=["POST"])
def volume():
    direction = request.form.get("dir")
    change_volume(direction)
    return redirect(url_for("index"))

# OLED kijelző frissítése WiFi státusszal (csak állapotváltozáskor)
def periodic_oled_update():
    was_offline = False
    while True:
        connected = wifi_is_connected()
        if not connected and not was_offline:
            oled.display_error("Wi-Fi OFFLINE")
            was_offline = True
        elif connected and was_offline:
            is_playing = (player_process is not None)
            oled.display_status(current_channel, is_playing)
            was_offline = False
        if connected and current_channel and player_process and player_process.poll() is not None:
            logging.warning(f"Stream megszakadt ({current_channel}), újraindítás...")
            start_player(channels[current_channel])            
        time.sleep(5)

def button_loop():
    global player_process, current_channel
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(17, GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(18, GPIO.IN, pull_up_down=GPIO.PUD_UP)

    while True:
        if GPIO.input(17) == GPIO.LOW:
            logging.info("Gombnyomás: következő csatorna")
            names = list(channels.keys())
            if current_channel and current_channel in names:
                idx = names.index(current_channel)
                next_idx = (idx + 1) % len(names)
            else:
                next_idx = 0
            current_channel = names[next_idx]
            start_player(channels[current_channel])
            is_playing = (player_process is not None)
            oled.display_status(current_channel, is_playing)
            logging.info(f"Csatorna váltva: {current_channel}")

            while GPIO.input(17) == GPIO.LOW:
                time.sleep(0.1)

        time.sleep(0.1)

        if GPIO.input(18) == GPIO.LOW:
            logging.info("Stop/Start gomb lenyomva")
            if player_process:
                stop_player()
                logging.info("Lejátszó leállítva")
                is_playing = (player_process is not None)
                oled.display_status(current_channel, is_playing)
            else:
                if current_channel:
                    success = start_player(channels[current_channel])
                    is_playing = (player_process is not None)
                    if success:
                        oled.display_status(current_channel, is_playing)
                    else:
                        oled.display_error("Playback Error")
            while GPIO.input(18) == GPIO.LOW:
                time.sleep(0.1)

        time.sleep(0.1)

if __name__ == "__main__":
    def start_default():
        global current_channel
        time.sleep(1)
        percent = int(volume_level * 100 / 32768)
        subprocess.run(["amixer", "set", "PCM", f"{percent}%"], check=False)

        start_player(DEFAULT_STREAM)
        current_channel = "Juventus Radio"
        is_playing = (player_process is not None)
        oled.display_status(current_channel, is_playing)

    threading.Thread(target=start_default, daemon=True).start()
    threading.Thread(target=button_loop, daemon=True).start()
    threading.Thread(target=periodic_oled_update, daemon=True).start()

    app.run(host="0.0.0.0", port=8080)
