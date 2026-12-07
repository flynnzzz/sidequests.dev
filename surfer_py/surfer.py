import os
import random
import select
import shutil
import sys
import termios
import tty
from os import terminal_size
from sys import stdin, stdout
from time import monotonic, sleep


class Player:
    def __init__(self, init_pos: tuple[int, int], character: str) -> None:
        self.x = init_pos[0]
        self.y = init_pos[1]
        self.lane = 1
        self.character = character

    def update_pos(self, key: str) -> None:
        size: terminal_size = shutil.get_terminal_size()
        step = int(size.columns / 4)

        match key:
            case "l":
                self.lane += 1
            case "h":
                self.lane -= 1
            case _:
                return

        self.lane = min(max(self.lane, 1), 3)
        self.x = self.lane * step

    def print(self) -> None:
        print_position(self.character, self.x, self.y)


class Train:
    def __init__(self, lane: int, length: int, speed: int) -> None:
        size: terminal_size = shutil.get_terminal_size()
        step = int(size.columns / 4)
        self.character = "[]"
        self.lane = lane
        self.length = length
        self.x = lane * step
        self.y = 0
        self.speed = speed
        self.dead = False

    def update_pos(self) -> None:
        size: terminal_size = shutil.get_terminal_size()
        self.y += self.speed
        if max(self.y - self.length, 0) > size.lines + 10:
            self.dead = True

    def print(self) -> None:
        for i in range(self.length):
            y = self.y - i
            if y < 1:
                continue
            print_position(self.character, self.x, y)
        for i in range(self.speed):
            tail_y = self.y - self.length - i
            if tail_y < 1:
                continue
            clear_position(self.x, tail_y)
            clear_position(self.x + 1, tail_y)


class TrainGenerator:
    def __init__(self) -> None:
        self.maxtrains: int = 3
        self.trains = []
        self.used = []
        self.lanes = [1, 2, 3]

    def random_lane(self, notused: list) -> int:
        return random.choice(notused) if len(notused) else 2

    def generate_train(self) -> None:
        if len(self.trains) < self.maxtrains:
            used = [t.lane for t in self.trains]
            notused = [x for x in self.lanes if x not in used]
            self.trains.append(
                Train(
                    self.random_lane(notused),
                    random.randint(3, 9),
                    random.randint(1, 3),
                )
            )

    def update_used(self) -> None:
        self.used = [t.lane for t in self.trains]

    def remove_offscreen(self, lines: int) -> None:
        self.trains = [t for t in self.trains if not t.dead]
        self.update_used()


def hide_cursor() -> None:
    stdout.write("\x1b[?25l")


def clear_terminal() -> None:
    stdout.write("\x1b[2J\033[H")


def print_position(c: str, x: int, y: int) -> None:
    stdout.write(f"\x1b[{y};{x}H{c}")


def clear_position(x: int, y: int) -> None:
    stdout.write(f"\x1b[{y};{x}H ")


def print_lanes() -> None:
    size: terminal_size = shutil.get_terminal_size()
    step = int(size.columns / 8)
    for i in range(size.lines):
        stdout.write(f"\x1b[{i};{step}H|")
        stdout.write(f"\x1b[{i};{3 * step}H|")
        stdout.write(f"\x1b[{i};{5 * step}H|")
        stdout.write(f"\x1b[{i};{7 * step}H|")


def print_hud(start_time: float) -> None:
    size = shutil.get_terminal_size()
    elapsed = int(monotonic() - start_time)
    lines = ["h/l: move  q: quit", f"Time: {elapsed}s"]
    for i, text in enumerate(lines, start=1):
        x = max(1, size.columns - len(text) + 1)
        print_position(text, x, i)


def play(p: Player, tg: TrainGenerator) -> None:
    fd = stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    frame = 0
    try:
        p.print()
        tty.setcbreak(fd)

        framerate: float = 15.0
        frequency: float = 1 / framerate
        start = monotonic()

        while True:
            frame += 1
            tg.generate_train()

            ready, _, _ = select.select([fd], [], [], 0)

            for t in tg.trains:
                t.update_pos()
                t.print()

            old_p_x = p.x
            old_p_y = p.y
            if ready:
                char = os.read(fd, 1).decode(errors="ignore")
                if "q" == char:
                    break
                elif char:
                    p.update_pos(char)

            print_lanes()
            print_hud(start)
            if (old_p_x, old_p_y) != (p.x, p.y):
                clear_position(old_p_x, old_p_y)
            p.print()

            train_coords = [(t.y, t.y - t.length, t.lane) for t in tg.trains]
            if any(t[1] <= p.y <= t[0] and p.lane == t[2] for t in train_coords):
                print("You Lost")
                break

            if frame % 20 == 0:
                tg.remove_offscreen(shutil.get_terminal_size().lines)

            stdout.flush()
            sleep(frequency)

    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

    exit_handler()


def main() -> int:

    hide_cursor()
    clear_terminal()
    stdout.flush()

    print_lanes()

    size: terminal_size = shutil.get_terminal_size()
    p = Player((int(size.columns / 4), size.lines - 4), "x")
    tg = TrainGenerator()
    play(p, tg)

    return 0


def exit_handler() -> None:
    stdout.write("\x1b[?25h")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        exit_handler()
    except KeyboardInterrupt:
        exit_handler()
