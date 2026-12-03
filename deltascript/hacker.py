"""`hdisplay`: a movie-style "hacking" screen. Purely visual: it only prints text."""

import random
import shutil
import time

GREEN = "\033[32m"
BRIGHT = "\033[92m"
DIM = "\033[2;32m"
BOLD = "\033[1;92m"
RED = "\033[1;31m"
RED_FLASH = "\033[1;97;41m"     # bold white on red
YELLOW = "\033[1;33m"
RESET = "\033[0m"
UP = "\033[{}A"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"

TOOLS = ["netscan", "ghostlink", "crackd", "shadowmap", "deltaroot", "packetstorm", "voidproxy", "hexkit"]
VERBS = ["Bypassing", "Injecting payload into", "Tunnelling through", "Spoofing", "Rerouting via",
         "Fingerprinting", "Escalating privileges on", "Decompiling firmware on"]
SYSTEMS = ["mainframe", "firewall", "gateway", "satellite uplink", "core router", "data vault",
           "auth server", "backup node", "proxy cluster"]
PROGRESS = ["Decrypting RSA-4096 keys", "Brute-forcing handshake", "Downloading /secure/archive.db",
            "Cracking hash table", "Uploading worm.delta", "Erasing access logs", "Compiling exploit"]
RAIN_CHARS = "0123456789ABCDEF@#$%&*+=<>/\\|{}[]"
ALERTS = ["INTRUSION DETECTED", "TRACE IN PROGRESS", "FIREWALL BREACH", "COUNTERMEASURES ACTIVE",
          "SECURITY LOCKDOWN", "UNAUTHORIZED ACCESS", "SYSTEM COMPROMISED"]

# Red flashes change at most 4 times a second (2 full flashes a second), well
# under the 3-per-second limit in photosensitivity guidelines.
FLASH_STEP = 0.25


class Screen:
    def __init__(self, out, seconds, sleep, rng, width, speed=1.0):
        self.out = out
        self.left = seconds
        self.speed = speed
        self.sleep_func = sleep
        self.rng = rng
        self.width = max(40, min(width, 120))

    def done(self):
        return self.left <= 0

    def pause(self, seconds, exact=False):
        if not exact:
            seconds *= self.speed
        self.left -= seconds
        self.out.flush()
        self.sleep_func(seconds)

    def line(self, text="", color=GREEN, delay=0.04):
        self.out.write(color + text[:self.width] + RESET + "\n")
        self.pause(delay)

    def type_out(self, text, color=BRIGHT, per_char=0.012):
        self.out.write(color)
        for ch in text:
            self.out.write(ch)
            self.pause(per_char)
        self.out.write(RESET + "\n")

    def ip(self):
        r = self.rng
        return f"10.{r.randint(0, 255)}.{r.randint(0, 255)}.{r.randint(1, 254)}"

    def hexdump(self, rows=None):
        r = self.rng
        addr = r.randint(0x7ff000000000, 0x7fffffffffff)
        for _ in range(rows or r.randint(4, 9)):
            data = [r.randint(0, 255) for _ in range(16)]
            hexes = " ".join(f"{b:02x}" for b in data)
            text = "".join(chr(b) if 33 <= b < 127 else "." for b in data)
            self.line(f"0x{addr:012x}  {hexes}  |{text}|", DIM, 0.03)
            addr += 16
            if self.done():
                return

    def progress(self):
        r = self.rng
        label = r.choice(PROGRESS)
        width = min(30, self.width - len(label) - 12)
        pct = 0
        while pct < 100 and not self.done():
            pct = min(100, pct + r.randint(3, 17))
            filled = width * pct // 100
            bar = "#" * filled + "-" * (width - filled)
            self.out.write(f"\r{GREEN}{label} [{bar}] {pct:3d}%{RESET}")
            self.pause(0.08)
        self.out.write("\n")

    def scan(self):
        r = self.rng
        for _ in range(r.randint(3, 6)):
            target = f"{r.choice(VERBS)} {r.choice(SYSTEMS)} {self.ip()}:{r.choice([22, 80, 443, 8080, 3389])}"
            self.out.write(GREEN + target + " ")
            for _ in range(r.randint(3, 8)):
                self.out.write(".")
                self.pause(0.05)
            status = r.choice([BRIGHT + "OK", BRIGHT + "OK", BRIGHT + "OK", "\033[33mRETRY"])
            self.out.write(" " + status + RESET + "\n")
            if self.done():
                return

    def rain(self, frames=None):
        r = self.rng
        cols = self.width - 1
        for _ in range(frames or r.randint(18, 30)):
            row = "".join(r.choice(RAIN_CHARS) if r.random() < 0.35 else " " for _ in range(cols))
            color = BRIGHT if r.random() < 0.2 else GREEN
            self.line(row, color, 0.035)
            if self.done():
                return

    def crack_password(self):
        r = self.rng
        secret = "".join(r.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
        found = 0
        while found < len(secret) and not self.done():
            for _ in range(4):
                guess = secret[:found] + "".join(r.choice(RAIN_CHARS) for _ in range(len(secret) - found))
                self.out.write(f"\r{GREEN}Cracking password: {BOLD}{guess[:found]}{GREEN}{guess[found:]}{RESET}")
                self.pause(0.04)
            found += 1
        self.out.write(f"\r{GREEN}Cracking password: {BOLD}{secret}{RESET}  {BRIGHT}FOUND{RESET}\n")

    # -- extra effects for hckdisplay ------------------------------------

    def glitch(self):
        r = self.rng
        for _ in range(r.randint(8, 16)):
            row = []
            for _ in range(self.width - 1):
                roll = r.random()
                if roll < 0.55:
                    row.append(" ")
                else:
                    color = RED if roll > 0.985 else (BRIGHT if roll > 0.85 else GREEN)
                    row.append(color + r.choice(RAIN_CHARS))
            self.out.write("".join(row) + RESET + "\n")
            self.pause(0.02)

    def columns(self):
        r = self.rng
        count = max(1, self.width // 26)
        for _ in range(r.randint(10, 18)):
            cells = []
            for _ in range(count):
                cells.append(f"{r.randint(0, 0xffff):04x}:" + " ".join(f"{r.randint(0, 255):02x}" for _ in range(6)))
            self.line("  ".join(cells), r.choice([GREEN, GREEN, DIM, BRIGHT]), 0.025)

    def red_alert(self):
        r = self.rng
        message = f"!!  {r.choice(ALERTS)}  !!"
        filler = "#" * (self.width - 1)
        block = [filler, message.center(self.width - 1), filler]
        for line in block:
            self.out.write(RED_FLASH + line + RESET + "\n")
        self.pause(FLASH_STEP, exact=True)
        for i in range(7):
            color = RED if i % 2 == 0 else RED_FLASH
            self.out.write(UP.format(len(block)))
            for line in block:
                self.out.write("\r" + color + line + RESET + "\n")
            self.pause(FLASH_STEP, exact=True)
        self.trace()

    def trace(self):
        r = self.rng
        pct = r.randint(40, 70)
        while pct < r.randint(90, 99):
            self.out.write(f"\r{RED}TRACE: {self.ip()} locating you... {pct}%{RESET}   ")
            pct += r.randint(2, 7)
            self.pause(0.12)
        self.out.write("\n")
        self.line(f"Rerouting through {self.ip()} -> {self.ip()} -> {self.ip()} ...", YELLOW, 0.3)
        self.line("Trace lost. Connection secure.", BRIGHT, 0.3)

    def banner(self):
        art = [
            "    _    ____ ____ _____ ____ ____     ____ ____      _    _   _ _____ _____ ____  ",
            "   / \\  / ___/ ___| ____/ ___/ ___|   / ___|  _ \\    / \\  | \\ | |_   _| ____|  _ \\ ",
            "  / _ \\| |  | |   |  _| \\___ \\___ \\  | |  _| |_) |  / _ \\ |  \\| | | | |  _| | | | |",
            " / ___ \\ |__| |___| |___ ___) |__) | | |_| |  _ <  / ___ \\| |\\  | | | | |___| |_| |",
            "/_/   \\_\\____\\____|_____|____/____/   \\____|_| \\_\\/_/   \\_\\_| \\_| |_| |_____|____/ ",
        ]
        self.out.write("\n")
        if self.width >= len(art[0]) + 1:
            for row in art:
                self.out.write(BOLD + row + RESET + "\n")
        else:
            self.out.write(BOLD + ">>>  ACCESS GRANTED  <<<" + RESET + "\n")
        self.out.write("\n")


def run(out, seconds=15, sleep=time.sleep, rng=None, width=None, clear=None):
    """Play the effect for about `seconds`. Ctrl-C stops it early."""
    rng = rng or random.Random()
    width = width or shutil.get_terminal_size((80, 24)).columns
    screen = Screen(out, seconds, sleep, rng, width)
    _play(screen, clear, crazy=False)


def run_forever(out, sleep=time.sleep, rng=None, width=None, clear=None):
    """The `hckdisplay` version: faster, glitchier, red alerts, and it never ends until Ctrl-C."""
    rng = rng or random.Random()
    width = width or shutil.get_terminal_size((80, 24)).columns
    screen = Screen(out, float("inf"), sleep, rng, width, speed=0.5)
    _play(screen, clear, crazy=True)


def _play(screen, clear, crazy):
    out, rng = screen.out, screen.rng
    out.write(HIDE_CURSOR)
    try:
        if clear:
            clear()
        screen.type_out("> Initializing DeltaScript intrusion suite v4.2 ...")
        screen.type_out(f"> Loading modules: {', '.join(rng.sample(TOOLS, 3))}")
        screen.type_out(f"> Target acquired: {screen.ip()}")
        if crazy:
            screen.type_out("> Mode: NO LIMITS. Press Ctrl-C to disconnect.", RED)
        screen.line()
        phases = [screen.hexdump, screen.scan, screen.progress, screen.rain, screen.crack_password]
        if crazy:
            phases += [screen.glitch, screen.columns, screen.glitch]
        last = None
        since_alert = 0
        while not screen.done():
            if crazy and since_alert >= 3 and rng.random() < 0.35:
                screen.red_alert()
                since_alert = 0
                last = None
                continue
            phase = rng.choice([p for p in phases if p != last])
            phase()
            last = phase
            since_alert += 1
        screen.banner()
    except KeyboardInterrupt:
        out.write(RESET + "\n" + GREEN + "[connection terminated]" + RESET + "\n")
    finally:
        out.write(RESET + SHOW_CURSOR)
        out.flush()
