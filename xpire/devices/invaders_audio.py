"""
The sound circuits of the Space Invaders board.

Taito/Midway schematic M051-00739-A005 and B005, as MAME describes it
(src/mame/midw8080/mw8080bw_a.cpp, invaders_discrete): each effect is an
analog circuit, built here from the blocks of xpire.devices.discrete with
the values of its components, and the program switches them with the bits
of output ports 3 and 5:

    port 3  bit 0  saucer (an SN76477 chip)
            bit 1  missile (the player's shot)
            bit 2  explosion (the player hit)
            bit 3  invader hit
            bit 4  bonus missile base (extra life)
            bit 5  amplifier on
    port 5  bits 0-3  fleet movement: the four notes of the march
            bit 4  saucer hit

The noise generator is shared by the missile and the explosion, and a
mixer adds the six effects for the amplifier. The saucer is an SN76477
chip (xpire.devices.sn76477), set up by its components as MAME does.

``InvadersAudio`` is a source of the board's speaker. The ports do not
change while it renders (the speaker renders up to each write before it
happens), so they are read once per buffer. An effect that is off and has
settled is not computed: its output is constant, its resting voltage. The
SN76477 is not computed while disabled: its output stays at its centre (its
oscillators, free running on the board, resume where they were).
"""

from typing import List, Optional

from xpire.devices.discrete import (
    NORTON_VBE,
    TTL_HIGH,
    CRFilter,
    LfsrNoise,
    NortonAmp,
    NortonOneShot,
    NortonOscillator,
    OpAmpMixer,
    ParallelResistors,
    RCFilter,
    Signal,
    SquareWave,
    Timer555Astable,
    TriggeredVCA,
)
from xpire.devices.sn76477 import SN76477

K = 1e3
M = 1e6
U = 1e-6
P = 1e-12

SAUCER_BIT = 0x01
MISSILE_BIT = 0x02
EXPLOSION_BIT = 0x04
INVADER_HIT_BIT = 0x08
BONUS_BIT = 0x10
AMP_ENABLE_BIT = 0x20
FLEET_BITS = 0x0F
SAUCER_HIT_BIT = 0x10

# MAME's DISCRETE_OUTPUT gain (volts to 16-bit samples) and the route of
# the circuits and of the SN76477 to the speaker.
OUTPUT_GAIN = 2500 * 0.5
FULL_SCALE = 32768
SAUCER_GAIN = 0.5

# An effect is at rest when, while off, its output moves less than this in
# a buffer (volts).
REST_SPREAD = 1e-4
# The board is quiet when every effect rests and the mix is below this
# (volts, well under a 16-bit step).
QUIET_LEVEL = 1e-3


class Effect:
    """
    One effect's circuit, from its input to the mixer. It is computed only
    while it is on or still sounding; once it is off and settled its output
    is its resting voltage, until it is switched on again.
    """

    def __init__(self) -> None:
        self.resting: Optional[float] = None

    def active(self, on: bool) -> bool:
        """Whether it must be computed: it is on, or still settling."""
        return on or self.resting is None

    def output(self, count: int, on: bool, *inputs) -> Signal:
        if on:
            self.resting = None
        elif self.resting is not None:
            return self.resting
        out = self.render(count, *inputs)
        if not on and max(out) - min(out) < REST_SPREAD:
            self.resting = out[-1]
        return out

    def render(self, count: int, *inputs) -> List[float]:  # pragma: no cover
        raise NotImplementedError


class SaucerHit(Effect):
    """IC B3 integrates the enable, which gates IC A4's VCO through B3."""

    def __init__(self, rate: int) -> None:
        super().__init__()
        self.enable = 0.0
        self.envelope = NortonAmp(rate, r2=100 * K, r3=1 * M, c=1 * U)  # B3 9
        self.osc = NortonOscillator(  # A4 5
            rate, "osc1", "cap", 1 * M, 470 * K, 100 * K, 120 * K, 1 * M, 0.1 * U
        )
        self.vco = NortonOscillator(  # A4 9
            rate, "vco1", "sqw", 1 * M, 470 * K, 680 * K, 1 * M, 1 * M, 470 * P
        )
        self.amp = NortonAmp(  # B3 10
            rate, r1=680 * K, r2=680 * K, r3=2.7 * M, r4=680 * K
        )

    def render(self, count: int) -> List[float]:
        envelope = self.envelope.render(count, 0.0, self.enable)
        vco = self.vco.render(count, self.osc.render(count))
        return self.amp.render(count, vco, envelope)


class Fleet(Effect):
    """
    IC F3, a 555 whose charge resistor is chosen by the four fleet bits
    (R126 + R127, R128, R129, R130), through two RC filters.
    """

    def __init__(self, rate: int) -> None:
        super().__init__()
        self.data = 0
        self.resistors = ParallelResistors([20 * K + 20 * K, 68 * K, 82 * K, 100 * K])
        self.timer = Timer555Astable(
            rate,
            r2=75 * K,
            c=0.1 * U,
            v_pos=5,
            v_charge=5 - 0.6,
            v_out_high=TTL_HIGH,
            energy=True,
        )
        self.filter1 = RCFilter(rate, 100, 4.7 * U)  # R132, C31
        self.filter2 = RCFilter(rate, 100 + 100, 10 * U)  # R132 + R133, C32

    def render(self, count: int) -> List[float]:
        r1 = self.resistors.table[self.data]
        out = self.timer.render(count, reset=1, r1=r1)
        return self.filter2.render(count, self.filter1.render(count, out))


class BonusBase(Effect):
    """IC F4, a 555 at about 7 Hz, gates a 480 Hz tone (IC F3, an AND)."""

    def __init__(self, rate: int) -> None:
        super().__init__()
        self.enable = 0
        self.timer = Timer555Astable(rate, r2=47 * K, c=1 * U, v_pos=5)
        self.tone = SquareWave(rate, 480, amplitude=1, duty=50, bias=0.5)

    def render(self, count: int) -> List[float]:
        timer = self.timer.render(count, reset=self.enable, r1=100 * K)
        tone = self.tone.render(count)
        if not self.enable:
            return [0.0] * count
        return [TTL_HIGH if t and s else 0.0 for t, s in zip(timer, tone)]


class InvaderHit(Effect):
    """
    IC D3's one-shot sets the envelope (D3 10), which gates the VCO of IC
    B4, swept by its slow oscillator, through D3 4.
    """

    def __init__(self, rate: int) -> None:
        super().__init__()
        self.trigger = 0.0
        self.one_shot = NortonOneShot(  # D3 9
            rate,
            r1=4.7 * M,
            r2=100 * K,
            r3=1 * M,
            r4=1 * M,
            r5=2.2 * M,
            c1=0.1 * U,
            c2=470 * P,
        )
        self.envelope = NortonAmp(rate, r2=10 * K, r3=1 * M, c=0.47 * U)  # D3 10
        self.osc = NortonOscillator(  # B4 5
            rate, "osc1", "cap", 1 * M, 10 * K, 100 * K, 120 * K, 1 * M, 0.1 * U
        )
        self.vco = NortonOscillator(  # B4 4
            rate, "vco1", "cap", 1 * M, 470 * K, 680 * K, 1 * M, 1 * M, 330 * P
        )
        self.amp = NortonAmp(  # D3 4
            rate, r1=470 * K, r2=680 * K, r3=2.7 * M, r4=680 * K
        )

    def render(self, count: int) -> List[float]:
        pulse = self.one_shot.render(count, self.trigger)
        envelope = self.envelope.render(count, 0.0, pulse)
        vco = self.vco.render(count, self.osc.render(count))
        return self.amp.render(count, vco, envelope)


class Missile(Effect):
    """
    The player's shot: IC B3's one-shot and envelope (B3 4, B3 5), past
    diode D1, sweep the VCO of IC C1, which the noise jitters; IC A3 mixes
    them and its VCA (A3 10) shapes the sound while the bit is on.
    """

    def __init__(self, rate: int) -> None:
        super().__init__()
        self.trigger = 0.0
        self.one_shot = NortonOneShot(  # B3 4
            rate,
            r1=4.7 * M,
            r2=100 * K,
            r3=1 * M,
            r4=1 * M,
            r5=2.2 * M,
            c1=1 * U,
            c2=470 * P,  # C12: 0.22 uF on Taito boards
        )
        self.envelope = NortonAmp(rate, r2=10 * K, r3=1.5 * M, c=0.22 * U)  # B3 5
        self.noise_filter = CRFilter(rate, 1 * M + 330 * K, 0.1 * U)  # C57
        self.noise_gain = 330 * K / (1 * M + 330 * K)  # R29 : R11
        self.vco = NortonOscillator(  # C1 4
            rate,
            "vco3",
            "sqw",
            r1=1 / (1 / (1 * M) + 1 / (330 * K)) + 1.5 * M,  # R29 || R11 + R12
            r2=1 * M,
            r3=560 * K,
            r4=2.2 * M,
            r5=1 * M,
            c=330 * P,
            r6=4.7 * M,
            r7=3.3 * M,  # R13: 2.2M on Taito boards
        )
        self.amp = NortonAmp(  # A3 9
            rate, r1=560 * K, r2=470 * K, r3=2.7 * M, r4=560 * K
        )
        self.vca = TriggeredVCA(  # A3 10
            rate,
            r1=2.7 * M,
            r2=560 * K,
            r4=560 * K,
            r5=1 * K,
            r6=0,
            r7=560 * K,
            c1=0.1 * U,
            v1=5,
        )

    def render(self, count: int, noise: List[float]) -> List[float]:
        pulse = self.one_shot.render(count, self.trigger)
        envelope = self.envelope.render(count, 0.0, pulse)
        # D1 drops half a volt.
        sweep = [min(12.0, max(0.0, v - 0.5)) for v in envelope]
        gain = self.noise_gain
        jitter = [v * gain for v in self.noise_filter.render(count, noise)]
        vco = self.vco.render(count, jitter, sweep)
        return self.vca.render(count, self.trigger, self.amp.render(count, vco, sweep))


class Explosion(Effect):
    """
    The player hit: IC D2's one-shot (D2 10) opens its VCA (D2 4) on the
    noise, through two RC filters (R84, C27; R85, C28).
    """

    def __init__(self, rate: int) -> None:
        super().__init__()
        self.trigger = 0.0
        self.one_shot = NortonOneShot(  # D2 10
            rate,
            r1=4.7 * M,
            r2=100 * K,
            r3=1 * M,
            r4=1 * M,
            r5=2.2 * M,
            c1=2.2 * U,
            c2=470 * P,
        )
        self.vca = TriggeredVCA(  # D2 4
            rate,
            r1=2.7 * M,
            r2=680 * K,
            r4=680 * K,
            r5=10 * K,
            r6=0,
            r7=680 * K,
            c1=1 * U,
            v1=12 - NORTON_VBE,
        )
        self.filter1 = RCFilter(rate, 5.6 * K, 0.1 * U)
        self.filter2 = RCFilter(rate, 5.6 * K + 6.8 * K, 0.1 * U)

    def render(self, count: int, noise: List[float]) -> List[float]:
        pulse = self.one_shot.render(count, self.trigger)
        out = self.vca.render(count, pulse, noise)
        return self.filter2.render(count, self.filter1.render(count, out))


class InvadersAudio:
    """
    The Space Invaders sound board's discrete circuits, a source of the
    speaker (see xpire.devices.speaker). ``sound_board`` holds the values
    the program last wrote to ports 3 and 5.
    """

    def __init__(self, sound_board, rate: int) -> None:
        self.sound_board = sound_board
        self.noise = LfsrNoise(rate, clock=7515, amplitude=12, bias=12.0 / 2)  # N5
        self.saucer_hit = SaucerHit(rate)
        self.fleet = Fleet(rate)
        self.bonus = BonusBase(rate)
        self.invader_hit = InvaderHit(rate)
        self.explosion = Explosion(rate)
        self.missile = Missile(rate)
        self.mixer = OpAmpMixer(
            rate,
            resistors=[
                200 * K,  # R78
                10 * K + 100 + 100,  # R134 + R133 + R132
                150 * K,  # R136
                200 * K,  # R59
                2 * K + 6.8 * K + 5.6 * K,  # R86 + R85 + R84
                150 * K,  # R28
            ],
            capacitors=[0, 0, 0, 0, 0, 0.001 * U],  # C11
            r_f=100 * K,  # R105
            c_amp=0.1 * U,  # C45
        )
        self.saucer = SN76477(
            rate,
            noise_clock_res=0,
            noise_filter_res=0,
            noise_filter_cap=0,
            decay_res=0,
            attack_decay_cap=0,
            attack_res=100 * K,
            amplitude_res=56 * K,
            feedback_res=10 * K,
            vco_voltage=0,
            vco_cap=0.1 * U,
            vco_res=8.2 * K,
            pitch_voltage=5.0,
            slf_cap=1 * U,
            slf_res=120 * K,
            one_shot_cap=0,
            one_shot_res=0,
            vco_mode=1,
            mixer=(0, 0, 0),  # the VCO alone
            envelope=(1, 0),  # the one-shot
            enable=1,  # disabled
        )
        self.quiet = False

    def render(self, count: int) -> List[float]:
        port_1 = self.sound_board.port_1
        port_2 = self.sound_board.port_2
        self.saucer.enable_w(0 if port_1 & SAUCER_BIT else 1)  # active low
        self.saucer_hit.enable = 12.0 if port_2 & SAUCER_HIT_BIT else 0.0
        self.fleet.data = port_2 & FLEET_BITS
        self.bonus.enable = 1 if port_1 & BONUS_BIT else 0
        self.invader_hit.trigger = 5.0 if port_1 & INVADER_HIT_BIT else 0.0
        self.explosion.trigger = 5.0 if port_1 & EXPLOSION_BIT else 0.0
        self.missile.trigger = 5.0 if port_1 & MISSILE_BIT else 0.0

        explosion_on = bool(self.explosion.trigger)
        missile_on = bool(self.missile.trigger)
        noise = None
        if self.explosion.active(explosion_on) or self.missile.active(missile_on):
            noise = self.noise.render(count)
        inputs = [
            self.saucer_hit.output(count, bool(self.saucer_hit.enable)),
            self.fleet.output(count, bool(self.fleet.data)),
            self.bonus.output(count, bool(self.bonus.enable)),
            self.invader_hit.output(count, bool(self.invader_hit.trigger)),
            self.explosion.output(count, explosion_on, noise),
            self.missile.output(count, missile_on, noise),
        ]
        saucer = None if self.saucer.enable else self.saucer.render(count)
        resting = not any(isinstance(signal, list) for signal in inputs)
        if resting and self.quiet and saucer is None:
            return []  # nothing sounds and the mixer has settled
        mix = self.mixer.render(count, *inputs)
        self.quiet = resting and max(map(abs, mix)) < QUIET_LEVEL
        if not port_1 & AMP_ENABLE_BIT:
            return []  # the amplifier is off: silence
        scale = OUTPUT_GAIN / FULL_SCALE
        if saucer is None:
            return [v * scale for v in mix]
        return [v * scale + s * SAUCER_GAIN for v, s in zip(mix, saucer)]
