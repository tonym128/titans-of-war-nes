#!/usr/bin/env python3
"""
Headless Mesen (libretro) NES Runner for Automated Testing & Screenshot Capture.
Supports full MMC5 (ExGrafix, 1MB PRG, 512KB CHR, Scanline IRQs) with hardware accuracy.
"""
import ctypes
import os
import sys
from PIL import Image
import numpy as np

LIBRETRO_PATH = "/usr/lib/libretro/mesen_libretro.so"

# Libretro constants
RETRO_ENVIRONMENT_SET_PIXEL_FORMAT = 10
RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY = 9
RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY = 31
RETRO_ENVIRONMENT_GET_LOG_INTERFACE = 27
RETRO_ENVIRONMENT_GET_VARIABLE = 15
RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE = 17
RETRO_ENVIRONMENT_SET_VARIABLES = 16
RETRO_ENVIRONMENT_GET_INPUT_BITMASKS = 51

RETRO_PIXEL_FORMAT_0RGB1555 = 0
RETRO_PIXEL_FORMAT_XRGB8888 = 1
RETRO_PIXEL_FORMAT_RGB565 = 2

RETRO_DEVICE_JOYPAD = 1
RETRO_DEVICE_ID_JOYPAD_B = 0
RETRO_DEVICE_ID_JOYPAD_Y = 1
RETRO_DEVICE_ID_JOYPAD_SELECT = 2
RETRO_DEVICE_ID_JOYPAD_START = 3
RETRO_DEVICE_ID_JOYPAD_UP = 4
RETRO_DEVICE_ID_JOYPAD_DOWN = 5
RETRO_DEVICE_ID_JOYPAD_LEFT = 6
RETRO_DEVICE_ID_JOYPAD_RIGHT = 7
RETRO_DEVICE_ID_JOYPAD_A = 8

RETRO_MEMORY_SYSTEM_RAM = 2

BTN_MAP = {
    "A": RETRO_DEVICE_ID_JOYPAD_A,
    "B": RETRO_DEVICE_ID_JOYPAD_B,
    "SELECT": RETRO_DEVICE_ID_JOYPAD_SELECT,
    "START": RETRO_DEVICE_ID_JOYPAD_START,
    "UP": RETRO_DEVICE_ID_JOYPAD_UP,
    "DOWN": RETRO_DEVICE_ID_JOYPAD_DOWN,
    "LEFT": RETRO_DEVICE_ID_JOYPAD_LEFT,
    "RIGHT": RETRO_DEVICE_ID_JOYPAD_RIGHT,
}


class RetroGameInfo(ctypes.Structure):
    _fields_ = [
        ("path", ctypes.c_char_p),
        ("data", ctypes.c_void_p),
        ("size", ctypes.c_size_t),
        ("meta", ctypes.c_char_p),
    ]


ENV_CB = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint, ctypes.c_void_p)
VIDEO_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_size_t)
AUDIO_CB = ctypes.CFUNCTYPE(None, ctypes.c_int16, ctypes.c_int16)
AUDIO_BATCH_CB = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t)
INPUT_POLL_CB = ctypes.CFUNCTYPE(None)
INPUT_STATE_CB = ctypes.CFUNCTYPE(ctypes.c_int16, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint)


class MesenRunner:
    def __init__(self, rom_path: str, lbl_path: str = None):
        self.lib = ctypes.CDLL(LIBRETRO_PATH)
        self.pixel_format = RETRO_PIXEL_FORMAT_0RGB1555
        self.last_frame = None
        self.frame_w = 256
        self.frame_h = 240
        self.buttons = set()
        self.audio_samples = 0
        self.audio_nonzero = 0
        self.frame_count = 0
        self._sys_dir_buf = ctypes.create_string_buffer(os.path.dirname(os.path.abspath(rom_path)).encode("utf-8"))
        self._sys_dir_ptr = ctypes.c_char_p(self._sys_dir_buf.value)

        # Load label symbols if present
        self.labels = {}
        if lbl_path is None:
            cand = rom_path.replace(".nes", ".lbl")
            if os.path.exists(cand):
                lbl_path = cand
        if lbl_path and os.path.exists(lbl_path):
            with open(lbl_path, "r") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 3 and parts[0] == "al":
                        addr = int(parts[1], 16)
                        name = parts[2].lstrip(".")
                        self.labels[name] = addr

        # Keep references to callbacks so GC never collects them
        self._env_cb = ENV_CB(self._on_env)
        self._video_cb = VIDEO_CB(self._on_video)
        self._audio_cb = AUDIO_CB(self._on_audio)
        self._audio_batch_cb = AUDIO_BATCH_CB(self._on_audio_batch)
        self._input_poll_cb = INPUT_POLL_CB(self._on_input_poll)
        self._input_state_cb = INPUT_STATE_CB(self._on_input_state)

        self.lib.retro_set_environment(self._env_cb)
        self.lib.retro_init()
        self.lib.retro_set_video_refresh(self._video_cb)
        self.lib.retro_set_audio_sample(self._audio_cb)
        self.lib.retro_set_audio_sample_batch(self._audio_batch_cb)
        self.lib.retro_set_input_poll(self._input_poll_cb)
        self.lib.retro_set_input_state(self._input_state_cb)

        with open(rom_path, "rb") as f:
            raw = f.read()
        self._rom_buf = (ctypes.c_uint8 * len(raw)).from_buffer_copy(raw)
        self._rom_path_buf = ctypes.create_string_buffer(os.path.abspath(rom_path).encode("utf-8"))
        info = RetroGameInfo()
        info.path = ctypes.cast(self._rom_path_buf, ctypes.c_char_p)
        info.data = ctypes.cast(self._rom_buf, ctypes.c_void_p)
        info.size = len(raw)
        info.meta = None

        self.lib.retro_load_game.argtypes = [ctypes.POINTER(RetroGameInfo)]
        self.lib.retro_load_game.restype = ctypes.c_bool
        if not self.lib.retro_load_game(ctypes.byref(info)):
            raise RuntimeError(f"Mesen failed to load ROM: {rom_path}")

        self.lib.retro_get_memory_data.argtypes = [ctypes.c_uint]
        self.lib.retro_get_memory_data.restype = ctypes.c_void_p
        self.lib.retro_get_memory_size.argtypes = [ctypes.c_uint]
        self.lib.retro_get_memory_size.restype = ctypes.c_size_t

        ram_ptr = self.lib.retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM)
        ram_sz = self.lib.retro_get_memory_size(RETRO_MEMORY_SYSTEM_RAM)
        self._ram = (ctypes.c_uint8 * ram_sz).from_address(ram_ptr) if ram_ptr and ram_sz else None

    def _on_env(self, cmd, data):
        if cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
            fmt = ctypes.cast(data, ctypes.POINTER(ctypes.c_int)).contents.value
            self.pixel_format = fmt
            return True
        if cmd in (RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY, RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY):
            ptr = ctypes.cast(data, ctypes.POINTER(ctypes.c_void_p))
            ptr[0] = ctypes.addressof(self._sys_dir_buf)
            return True
        if cmd == RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_bool))[0] = False
            return True
        return False

    def _on_video(self, data, width, height, pitch):
        if not data:
            return
        self.frame_w = width
        self.frame_h = height
        if self.pixel_format == RETRO_PIXEL_FORMAT_XRGB8888:
            buf = (ctypes.c_uint8 * (pitch * height)).from_address(data)
            arr = np.frombuffer(buf, dtype=np.uint8).reshape((height, pitch // 4, 4))[:, :width, :]
            # Little-endian XRGB8888 -> bytes are B, G, R, X
            rgb = arr[:, :, [2, 1, 0]].copy()
        elif self.pixel_format == RETRO_PIXEL_FORMAT_RGB565:
            buf = (ctypes.c_uint16 * ((pitch // 2) * height)).from_address(data)
            arr = np.frombuffer(buf, dtype=np.uint16).reshape((height, pitch // 2))[:, :width]
            r = ((arr >> 11) & 0x1F) * 255 // 31
            g = ((arr >> 5) & 0x3F) * 255 // 63
            b = (arr & 0x1F) * 255 // 31
            rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
        else:
            buf = (ctypes.c_uint16 * ((pitch // 2) * height)).from_address(data)
            arr = np.frombuffer(buf, dtype=np.uint16).reshape((height, pitch // 2))[:, :width]
            r = ((arr >> 10) & 0x1F) * 255 // 31
            g = ((arr >> 5) & 0x1F) * 255 // 31
            b = (arr & 0x1F) * 255 // 31
            rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
        self.last_frame = rgb

    def _on_audio(self, left, right):
        self.audio_samples += 1
        if abs(left) > 4 or abs(right) > 4:
            self.audio_nonzero += 1

    def _on_audio_batch(self, data, frames):
        self.audio_samples += frames
        if frames > 0 and data:
            # Safe ctypes slice without numpy pointer assumptions
            n = min(frames * 2, 128)
            for i in range(0, n, 4):
                if abs(data[i]) > 4:
                    self.audio_nonzero += frames
                    break
        return frames

    def _on_input_poll(self):
        pass

    def _on_input_state(self, port, device, index, btn_id):
        if port == 0 and device == RETRO_DEVICE_JOYPAD:
            return 1 if btn_id in self.buttons else 0
        return 0

    def hold(self, btns):
        self.buttons = {BTN_MAP[b] for b in btns}

    def tap(self, btn, hold_frames=3, release_frames=4):
        self.hold([btn])
        self.step(hold_frames)
        self.hold([])
        self.step(release_frames)

    def step(self, n=1):
        for _ in range(n):
            self.lib.retro_run()
            self.frame_count += 1

    def ram(self, addr_or_name, offset=0):
        if isinstance(addr_or_name, str):
            addr = self.labels[addr_or_name] + offset
        else:
            addr = addr_or_name + offset
        return int(self._ram[addr & 0x7FF])

    def wram(self, addr_or_name, offset=0):
        """Cartridge RAM ($6000-$7FFF)."""
        if isinstance(addr_or_name, str):
            addr_or_name = self.labels[addr_or_name]
        ptr = self.lib.retro_get_memory_data(0)         # RETRO_MEMORY_SAVE_RAM
        return (ctypes.c_uint8 * 0x2000).from_address(ptr)[addr_or_name + offset - 0x6000]

    def set_ram(self, addr_or_name, val, offset=0):
        if isinstance(addr_or_name, str):
            addr = self.labels[addr_or_name] + offset
        else:
            addr = addr_or_name + offset
        self._ram[addr & 0x7FF] = val & 0xFF

    def save_shot(self, path: str, scale: int = 2):
        if self.last_frame is None:
            raise RuntimeError("No frame rendered yet")
        img = Image.fromarray(self.last_frame, mode="RGB")
        if scale > 1:
            img = img.resize((self.frame_w * scale, self.frame_h * scale), Image.NEAREST)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        img.save(path)

    def close(self):
        self.lib.retro_unload_game()
        self.lib.retro_deinit()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: mesen_runner.py <rom.nes> [out.png] [frames]")
        sys.exit(1)
    rom = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/mesen_test.png"
    frames = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    r = MesenRunner(rom)
    r.step(frames)
    r.save_shot(out)
    print(f"Rendered {frames} frames ({r.frame_w}x{r.frame_h}, audio_nz={r.audio_nonzero}/{r.audio_samples}) -> {out}")
    r.close()
