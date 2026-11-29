import ctypes
import importlib.util
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = ROOT / "whatsapp_sender.py"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

spec = importlib.util.spec_from_file_location("whatsapp_sender", SPEC)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class WhatsAppWin32PasteTests(unittest.TestCase):
    def test_patch_pyautogui_vk_mapping_restores_latin_keys_when_broken_by_arabic_layout(self):
        import pyautogui._pyautogui_win as win_mod

        fake_map = dict(win_mod.keyboardMapping)
        for ch in ("a", "c", "v", "z", "A", "V"):
            fake_map[ch] = -1
        fake_map["0"] = None
        fake_map["custom_sentinel"] = 0x999

        with patch.dict(win_mod.keyboardMapping, fake_map, clear=True):
            module._patch_pyautogui_windows_vk_mapping()
            self.assertEqual(win_mod.keyboardMapping["a"], ord("A"))
            self.assertEqual(win_mod.keyboardMapping["c"], ord("C"))
            self.assertEqual(win_mod.keyboardMapping["v"], ord("V"))
            self.assertEqual(win_mod.keyboardMapping["z"], ord("Z"))
            self.assertEqual(win_mod.keyboardMapping["A"], 0x100 | ord("A"))
            self.assertEqual(win_mod.keyboardMapping["V"], 0x100 | ord("V"))
            self.assertEqual(win_mod.keyboardMapping["0"], ord("0"))
            self.assertEqual(win_mod.keyboardMapping["custom_sentinel"], 0x999)

    def test_win32_input_struct_size_matches_platform_abi(self):
        expected_size = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(module._INPUT), expected_size)

    def test_win32_shortcuts_emit_exact_vk_sequences(self):
        cases = [
            (module.win32_paste, module.VK_V),
            (module.win32_select_all, module.VK_A),
            (module.win32_copy, module.VK_C),
        ]
        for func, target_vk in cases:
            events = []

            def fake_send_vk(vk_code, key_up=False):
                events.append((vk_code, key_up))
                return True

            with (
                patch.object(module, "_win32_send_vk", side_effect=fake_send_vk),
                patch.object(module, "random_delay", return_value=0.0),
            ):
                func()

            self.assertEqual(
                events,
                [
                    (module.VK_CONTROL, False),
                    (target_vk, False),
                    (target_vk, True),
                    (module.VK_CONTROL, True),
                ],
            )

    def test_win32_send_ctrl_key_always_releases_ctrl_on_error(self):
        events = []

        def fake_send_vk(vk_code, key_up=False):
            events.append((vk_code, key_up))
            if vk_code == module.VK_V and not key_up:
                raise RuntimeError("simulated error mid-combo")
            return True

        with (
            patch.object(module, "_win32_send_vk", side_effect=fake_send_vk),
            patch.object(module, "random_delay", return_value=0.0),
        ):
            with self.assertRaises(RuntimeError):
                module.win32_send_ctrl_key(module.VK_V)

        self.assertEqual(
            events,
            [
                (module.VK_CONTROL, False),
                (module.VK_V, False),
                (module.VK_CONTROL, True),
            ],
        )


if __name__ == "__main__":
    unittest.main()
