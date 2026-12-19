"""
Tests for the Space Invaders sound board: the latches of ports 3 and 5.
"""

import unittest
import unittest.mock

from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2, SoundBoard
from xpire.exceptions import InvalidWritePort


class TestSoundBoard(unittest.TestCase):

    def setUp(self):
        self.speaker = unittest.mock.Mock()
        self.board = SoundBoard(self.speaker)

    def test_starts_with_every_circuit_off(self):
        self.assertEqual((self.board.port_1, self.board.port_2), (0, 0))

    def test_latches_each_port(self):
        self.board.write(0x22, SOUND_PORT_1)
        self.board.write(0x11, SOUND_PORT_2)
        self.assertEqual((self.board.port_1, self.board.port_2), (0x22, 0x11))

    def test_the_speaker_renders_up_to_the_write_before_it_changes(self):
        seen = []
        self.speaker.update.side_effect = lambda: seen.append(self.board.port_1)
        self.board.write(0x22, SOUND_PORT_1)
        self.assertEqual(seen, [0x00])  # rendered with the old value

    def test_without_a_speaker_it_only_latches(self):
        board = SoundBoard()
        board.write(0x01, SOUND_PORT_2)
        self.assertEqual(board.port_2, 0x01)

    def test_invalid_port(self):
        with self.assertRaises(InvalidWritePort):
            self.board.write(0x00, 0x04)
        self.speaker.update.assert_not_called()


if __name__ == "__main__":
    unittest.main()
