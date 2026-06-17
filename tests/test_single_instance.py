import unittest
from uuid import uuid4

from cvrx_translator.single_instance import SingleInstance


class SingleInstanceTests(unittest.TestCase):
    def test_single_instance_can_be_constructed(self) -> None:
        instance = SingleInstance()

        self.assertIn("CVRXTranslator", instance.mutex_name)
        self.assertIn("CVRXTranslator", instance.activation_event_name)

    def test_second_instance_signals_first_instance(self) -> None:
        suffix = uuid4().hex
        first = SingleInstance(
            mutex_name=fr"Local\CVRXTranslatorTestMutex{suffix}",
            activation_event_name=fr"Local\CVRXTranslatorTestEvent{suffix}",
        )
        second = SingleInstance(
            mutex_name=first.mutex_name,
            activation_event_name=first.activation_event_name,
        )

        self.assertTrue(first.acquire())
        try:
            self.assertFalse(second.acquire())
            self.assertTrue(first.consume_activation_signal())
        finally:
            second.release()
            first.release()


if __name__ == "__main__":
    unittest.main()
