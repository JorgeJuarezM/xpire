"""
Tests for the Space Invaders sound board.
"""

import unittest
import unittest.mock

from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2, SoundBoard, Sounds
from xpire.exceptions import InvalidWritePort

AMP = 0x20


class TestSoundBoard(unittest.TestCase):

    def setUp(self):
        self.player = unittest.mock.Mock()
        self.board = SoundBoard(self.player)

    def played(self):
        return [c.args[0] for c in self.player.play.call_args_list]

    def test_rising_edges_on_port_1_play_effects(self):
        self.board.write(AMP, SOUND_PORT_1)
        self.board.write(AMP | 0x02 | 0x08, SOUND_PORT_1)

        self.assertEqual(self.played(), [Sounds.SHOT, Sounds.INVADER_DIE])

    def test_every_port_1_effect(self):
        self.board.write(AMP, SOUND_PORT_1)
        self.board.write(AMP | 0x1E, SOUND_PORT_1)

        self.assertEqual(
            self.played(),
            [Sounds.SHOT, Sounds.PLAYER_DIE, Sounds.INVADER_DIE, Sounds.EXTENDED_PLAY],
        )

    def test_every_port_2_effect(self):
        self.board.write(AMP, SOUND_PORT_1)
        for bit in (0x01, 0x02, 0x04, 0x08, 0x10):
            self.board.write(bit, SOUND_PORT_2)

        self.assertEqual(
            self.played(),
            [
                Sounds.FLEET_1,
                Sounds.FLEET_2,
                Sounds.FLEET_3,
                Sounds.FLEET_4,
                Sounds.UFO_HIT,
            ],
        )

    def test_a_held_bit_does_not_retrigger(self):
        self.board.write(AMP | 0x02, SOUND_PORT_1)
        self.board.write(AMP | 0x02, SOUND_PORT_1)
        self.board.write(AMP, SOUND_PORT_1)
        self.board.write(AMP | 0x02, SOUND_PORT_1)

        self.assertEqual(self.played(), [Sounds.SHOT, Sounds.SHOT])

    def test_amplifier_off_is_silent(self):
        self.board.write(0x02, SOUND_PORT_1)
        self.board.write(0x01, SOUND_PORT_2)

        self.player.play.assert_not_called()
        self.assertFalse(self.board.amp_enabled)

    def test_ufo_loops_while_its_bit_is_set(self):
        self.board.write(AMP | 0x01, SOUND_PORT_1)
        self.board.write(AMP | 0x01 | 0x02, SOUND_PORT_1)
        self.board.write(AMP, SOUND_PORT_1)

        self.assertEqual(
            self.player.set_looping.call_args_list,
            [
                unittest.mock.call(Sounds.UFO, True),
                unittest.mock.call(Sounds.UFO, False),
            ],
        )

    def test_ufo_stops_when_the_amplifier_is_turned_off(self):
        self.board.write(AMP | 0x01, SOUND_PORT_1)
        self.board.write(0x01, SOUND_PORT_1)

        self.player.set_looping.assert_called_with(Sounds.UFO, False)
        self.assertFalse(self.board.ufo_playing)

    def test_without_player_it_is_silent(self):
        board = SoundBoard()
        board.write(AMP | 0x03, SOUND_PORT_1)
        board.write(0x01, SOUND_PORT_2)

        self.assertTrue(board.ufo_playing)

    def test_invalid_port(self):
        with self.assertRaises(InvalidWritePort):
            self.board.write(0x01, 0x06)
