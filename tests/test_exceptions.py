"""
Tests for the emulator's exception hierarchy.
"""

import builtins
import inspect
import unittest

import xpire.exceptions as exceptions
from xpire.exceptions import XpireError


class TestExceptions(unittest.TestCase):

    def test_module_does_not_shadow_builtin_base_exception(self):
        self.assertNotIn("BaseException", vars(exceptions))
        self.assertIs(BaseException, builtins.BaseException)

    def test_all_emulator_exceptions_derive_from_xpire_error(self):
        classes = [
            cls
            for _, cls in inspect.getmembers(exceptions, inspect.isclass)
            if cls.__module__ == exceptions.__name__
        ]
        self.assertGreater(len(classes), 1)
        for cls in classes:
            with self.subTest(exception=cls.__name__):
                self.assertTrue(issubclass(cls, XpireError))

    def test_message_is_the_string_of_the_exception(self):
        error = XpireError("something failed")
        self.assertEqual(error.message, "something failed")
        self.assertEqual(str(error), "something failed")
        self.assertEqual(error.args, ("something failed",))
