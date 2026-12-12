"""
Test class for DAA Instruction.

Thanks to GunshipPenguin for the test cases.
    https://github.com/GunshipPenguin/lib8080/blob/master/test/unit/instructions/daa_test.c
"""

from tests.base.intel_8080 import Intel8080_Base


def bcd_encode(n):
    l = (n % 10) & 0x0F
    h = (n // 10) & 0x0F
    return (h << 4) | l


def bcd_decode(n):
    l = n & 0x0F
    h = (n >> 4) & 0x0F
    return (h * 10) + l


class Test_DAA_Instruction(Intel8080_Base):

    def test_cycles(self):
        self.cpu.write_memory_byte(0x0000, 0x27)  # DAA
        self.cpu.registers.A = 0x11
        self.cpu.execute_instruction()
        self.assertEqual(self.cpu.cycles, 4)

    def test_1_plus_1(self):
        self.cpu.write_memory_byte(0x0000, 0x80)  # ADD 8
        self.cpu.write_memory_byte(0x0001, 0x27)  # DAA

        self.cpu.registers.A = bcd_encode(1)
        self.cpu.registers.B = bcd_encode(1)

        self.cpu.execute_instruction()
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 2)
        self.assertFalse(self.cpu.flags.A)
        self.assertFalse(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 2)

    def test_9_plus_1(self):
        self.cpu.write_memory_byte(0x0000, 0x80)  # ADD 8
        self.cpu.write_memory_byte(0x0001, 0x27)  # DAA

        self.cpu.registers.A = bcd_encode(9)
        self.cpu.registers.B = bcd_encode(1)

        self.cpu.execute_instruction()
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 10)
        self.assertTrue(self.cpu.flags.A)
        self.assertFalse(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 2)

    def test_9_plus_10(self):
        self.cpu.write_memory_byte(0x0000, 0x80)  # ADD 8
        self.cpu.write_memory_byte(0x0001, 0x27)  # DAA

        self.cpu.registers.A = bcd_encode(9)
        self.cpu.registers.B = bcd_encode(10)

        self.cpu.execute_instruction()
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 19)
        self.assertFalse(self.cpu.flags.A)
        self.assertFalse(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 2)

    def test_22_plus_39(self):
        self.cpu.write_memory_byte(0x0000, 0x80)  # ADD 8
        self.cpu.write_memory_byte(0x0001, 0x27)  # DAA

        self.cpu.registers.A = bcd_encode(22)
        self.cpu.registers.B = bcd_encode(39)

        self.cpu.execute_instruction()
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 61)
        self.assertTrue(self.cpu.flags.A)
        self.assertFalse(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 2)

    def test_95_plus_20(self):
        self.cpu.write_memory_byte(0x0000, 0x80)  # ADD 8
        self.cpu.write_memory_byte(0x0001, 0x27)  # DAA

        self.cpu.registers.A = bcd_encode(95)
        self.cpu.registers.B = bcd_encode(20)

        self.cpu.execute_instruction()
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 15)
        self.assertFalse(self.cpu.flags.A)
        self.assertTrue(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 2)

    def test_daa_0x3f(self):
        self.cpu.write_memory_byte(0x0000, 0x27)  # DAA
        self.cpu.registers.A = 0x3F

        self.cpu.execute_instruction()

        self.assertEqual(self.cpu.registers.A, 0x45)
        self.assertTrue(self.cpu.flags.A)
        self.assertFalse(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 1)

    def test_daa_0xfa(self):
        self.cpu.write_memory_byte(0x0000, 0x27)
        self.cpu.registers.A = 0xFA

        self.cpu.execute_instruction()

        self.assertEqual(self.cpu.registers.A, 0x60)
        self.assertTrue(self.cpu.flags.A)
        self.assertTrue(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 1)

    def test_daa_0x11(self):
        self.cpu.write_memory_byte(0x0000, 0x27)
        self.cpu.registers.A = 0x11
        self.cpu.flags.C = True

        self.cpu.execute_instruction()

        self.assertEqual(self.cpu.registers.A, 0x71)
        self.assertFalse(self.cpu.flags.A)
        # DAA never clears the carry: it stays set (Intel 8080 manual).
        self.assertTrue(self.cpu.flags.C)
        self.assertEqual(self.cpu.PC, 1)

    def test_daa_20_minus_3(self):
        """
        /*
        * Steps in decimal subtraction on the 8080
        *
        * 1) Set the carry bit to 1 indicating no borrow
        * 2) Load the accumulator with 0x99 representing 99 in decimal
        * 3) Add 0 to the accumulator with carry producing either 0x99 or 0x9A and
        *    resetting the carry bit
        * 4) Subtract the subtrahend digits from the accumulator producing either 99's
        *    or 100's complement
        * 5) Add the minuend digits to the accumulator
        * 6) Use DAA to make sure the result in the accumulator is in decimal format
        *    and to indicate a borrow in the carry bit if one occurred
        * 7) If there are more digits to subtract, got to step 2, otherwise, stop
        */
        """

        #   1
        self.cpu.flags.C = True

        #  2
        self.cpu.registers.A = 0x99
        self.cpu.registers.B = 0x00

        #  3
        self.cpu.write_memory_byte(0x0000, 0x88)  # ADC B
        self.cpu.execute_instruction()

        self.assertEqual(self.cpu.registers.A, 0x9A)
        self.assertFalse(self.cpu.flags.C)

        #  4
        self.cpu.registers.B = 3
        self.cpu.write_memory_byte(0x0001, 0x90)  # SUB B
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 97)

        #  5
        self.cpu.registers.B = bcd_encode(20)
        self.cpu.write_memory_byte(0x0002, 0x80)  # ADD B
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 117)

        #  6
        self.cpu.write_memory_byte(0x0003, 0x27)
        self.cpu.execute_instruction()

        self.assertEqual(bcd_decode(self.cpu.registers.A), 17)
        self.assertTrue(self.cpu.flags.C)


def reference_daa(a: int, aux_carry: bool, carry: bool) -> tuple:
    """
    DAA as described step by step in the Intel 8080 manual.

    Returns (accumulator, flags byte).
    """
    ac = False
    if (a & 0x0F) > 9 or aux_carry:
        ac = (a & 0x0F) + 0x06 > 0x0F
        a += 0x06
        if a > 0xFF:
            carry = True
        a &= 0xFF
    if (a >> 4) > 9 or carry:
        a += 0x60
        if a > 0xFF:
            carry = True
        a &= 0xFF

    flags = 0x02
    flags |= 0x80 if a & 0x80 else 0
    flags |= 0x40 if a == 0 else 0
    flags |= 0x10 if ac else 0
    flags |= 0x04 if bin(a).count("1") % 2 == 0 else 0
    flags |= 0x01 if carry else 0
    return a, flags


class Test_DAA_Exhaustive(Intel8080_Base):

    def test_all_inputs(self):
        for a in range(0x100):
            for aux_carry in (False, True):
                for carry in (False, True):
                    with self.subTest(A=f"0x{a:02X}", AC=aux_carry, CY=carry):
                        self.cpu.flags.clear_flags()
                        self.cpu.flags.A = aux_carry
                        self.cpu.flags.C = carry
                        self.cpu.registers.A = a

                        self.cpu.daa()

                        self.assertEqual(
                            (self.cpu.registers.A, self.cpu.flags.get_flags()),
                            reference_daa(a, aux_carry, carry),
                        )

    def test_bcd_addition_of_every_pair(self):
        """ADD + DAA gives the decimal sum of any two BCD numbers 0..99."""
        for x in range(100):
            for y in range(100):
                with self.subTest(x=x, y=y):
                    self.cpu.flags.clear_flags()
                    self.cpu.registers.A = bcd_encode(x)
                    self.cpu.registers.B = bcd_encode(y)

                    self.cpu.add_reg("B")
                    self.cpu.daa()

                    total = x + y
                    self.assertEqual(bcd_decode(self.cpu.registers.A), total % 100)
                    self.assertEqual(self.cpu.flags.C, total >= 100)

    def test_space_invaders_credit_decrement(self):
        """Space Invaders subtracts one credit by adding 0x99 and running DAA."""
        self.cpu.registers.A = 0x01
        self.cpu.registers.B = 0x99
        self.cpu.add_reg("B")
        self.assertEqual(self.cpu.registers.A, 0x9A)

        self.cpu.daa()

        self.assertEqual(self.cpu.registers.A, 0x00)
        self.assertTrue(self.cpu.flags.C)
