import os
import unittest
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "test-token")
import bot

class ScreeningBotTests(unittest.TestCase):
    def test_both_questionnaires_have_21_items(self):
        self.assertEqual(len(bot.BDI), 21)
        self.assertEqual(len(bot.BAI_ITEMS), 21)

    def test_depression_item_21_scoring_order(self):
        self.assertEqual(bot.BDI[20], (
            "В последнее время я не замечал изменения своего интереса к сексу.",
            "Меня меньше занимают проблемы секса, чем раньше.",
            "Сейчас я значительно меньше интересуюсь сексуальными проблемами, чем раньше.",
            "Я полностью утратил сексуальный интерес.",
        ))

    def test_anxiety_score_boundaries(self):
        self.assertEqual(bot.anxiety_level(0), "незначительный уровень тревоги по ключу этой версии")
        self.assertEqual(bot.anxiety_level(21), "незначительный уровень тревоги по ключу этой версии")
        self.assertEqual(bot.anxiety_level(22), "средняя выраженность тревоги по ключу этой версии")
        self.assertEqual(bot.anxiety_level(35), "средняя выраженность тревоги по ключу этой версии")
        self.assertEqual(bot.anxiety_level(36), "высокая тревога по ключу этой версии")
        self.assertEqual(bot.anxiety_level(63), "высокая тревога по ключу этой версии")

    def test_result_is_sent_to_practitioner_only_after_opt_in(self):
        for consent, expected_messages in ((False, 1), (True, 2)):
            bot.sessions.clear()
            bot.sessions[123] = {"kind": "d", "index": 21, "answers": [0] * 21, "share": consent}
            with patch.object(bot, "send") as send_user, patch.object(bot, "call") as api_call:
                bot.result(123)
                self.assertEqual(send_user.call_count, 1)
                practitioner_sends = [c for c in api_call.call_args_list if c.args[0] == "sendMessage"]
                self.assertEqual(len(practitioner_sends), expected_messages - 1)
                if consent:
                    payload = practitioner_sends[0].args[1]
                    self.assertIn("Telegram ID: 123", payload["text"])
                    self.assertIn("Баллы: 0", payload["text"])

    def test_cancel_discards_in_memory_session(self):
        bot.sessions[99] = {"answers": [1]}
        with patch.object(bot, "send"):
            bot.handle({"message": {"chat": {"id": 99}, "text": "/cancel"}})
        self.assertNotIn(99, bot.sessions)

    def test_first_start_explains_purpose_and_offers_no_tracking_first(self):
        message = {"message": {"chat": {"id": 99}, "text": "/start ig_story"}}
        with patch.object(bot, "send") as send, patch.object(
            bot, "ensure_tracking", return_value=False
        ), patch.object(bot, "track_event") as track:
            bot.handle(message)

        chat, text, markup = send.call_args.args
        self.assertEqual(chat, 99)
        self.assertIn("Я Ирина Романова, психолог", text)
        self.assertIn("не ставят диагноз", text)
        self.assertIn("/delete_me", text)
        choices = [row[0]["callback_data"] for row in markup["inline_keyboard"]]
        self.assertEqual(choices, ["analytics:no", "analytics:yes:ig_story"])
        track.assert_not_called()

    def test_no_tracking_opens_all_three_menu_options(self):
        callback = {"callback_query": {
            "id": "test", "message": {"chat": {"id": 99}}, "data": "analytics:no"
        }}
        with patch.object(bot, "call"), patch.object(bot, "send") as send, patch.object(
            bot, "forget_person"
        ) as forget, patch.object(bot, "track_event") as track:
            bot.handle(callback)

        forget.assert_called_once_with(99)
        track.assert_not_called()
        chat, text, markup = send.call_args.args
        self.assertEqual(chat, 99)
        self.assertIn("без статистики", text)
        choices = [row[0]["callback_data"] for row in markup["inline_keyboard"]]
        self.assertEqual(choices, ["booking", "start:a", "start:d"])

    def test_returning_user_keeps_existing_consent_and_can_open_menu(self):
        message = {"message": {"chat": {"id": 99}, "text": "/start"}}
        with patch.dict(bot.journeys, {99: {"stage": "started"}}), patch.object(
            bot, "ensure_tracking", return_value=True
        ), patch.object(bot, "track_event") as track, patch.object(bot, "send") as send:
            bot.handle(message)
        track.assert_called_once_with(99, "start", "started")
        self.assertIn("С возвращением", send.call_args.args[1])
        self.assertEqual(send.call_args.args[2]["inline_keyboard"][0][0]["callback_data"], "booking")


if __name__ == "__main__":
    unittest.main()
