import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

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

    def test_only_current_question_advances_and_result_follows_all_answers(self):
        def click(data):
            bot.handle({"callback_query": {
                "id": "test", "message": {"chat": {"id": 123}}, "data": data
            }})
        for kind, prefix in (("a", "Симптом"), ("d", "Вопрос")):
            with self.subTest(kind=kind), patch.dict(bot.sessions, {}, clear=True), patch.object(
                bot, "send"
            ) as send, patch.object(bot, "call"), patch.object(
                bot, "track_event"
            ) as track, patch.object(bot, "touch_journey"):
                click(f"private:{kind}")
                old_run = send.call_args.args[2]["inline_keyboard"][0][0]["callback_data"]
                click(f"private:{kind}")
                click(old_run)
                click("ans:0")
                self.assertEqual(bot.sessions[123]["answers"], [])
                expected = []
                for index in range(21):
                    _, text, markup = send.call_args.args
                    self.assertTrue(text.startswith(f"{prefix} {index + 1} из 21"))
                    choice = 0 if index == 8 else index % 4
                    data = markup["inline_keyboard"][choice // 2][choice % 2]["callback_data"]
                    click(data[:-1] + "9")
                    self.assertEqual(bot.sessions[123]["answers"], expected)
                    click(data)
                    expected.append(choice)
                    call_count = send.call_count
                    click(data)
                    click(data)
                    self.assertEqual(send.call_count, call_count)
                    if index < 20:
                        self.assertEqual(bot.sessions[123]["answers"], expected)
                self.assertNotIn(123, bot.sessions)
                self.assertTrue(send.call_args.args[1].startswith("Опрос завершён."))
                self.assertEqual(len([c for c in track.call_args_list if c.args[1] == "test_completed"]), 1)

    def test_incomplete_anxiety_result_is_not_sent(self):
        with patch.dict(bot.sessions, {123: {"kind": "a", "index": 20, "answers": [1] * 20}}), patch.object(
            bot, "send"
        ) as send, patch.object(bot, "track_event") as track:
            bot.result(123)
            self.assertIn(123, bot.sessions)
            send.assert_not_called()
            track.assert_not_called()

    def test_cancel_discards_in_memory_session(self):
        bot.sessions[99] = {"answers": [1]}
        with patch.object(bot, "send"):
            bot.handle({"message": {"chat": {"id": 99}, "text": "/cancel"}})
        self.assertNotIn(99, bot.sessions)

    def test_first_start_opens_menu_without_prompting_for_analytics(self):
        message = {"message": {"chat": {"id": 99}, "text": "/start ig_story"}}
        with patch.object(bot, "send") as send, patch.object(
            bot, "ensure_tracking", return_value=False
        ), patch.object(bot, "track_event") as track, patch.object(bot, "save_person") as save:
            bot.handle(message)
        chat, text, markup = send.call_args.args
        self.assertEqual(chat, 99)
        self.assertIn("Я Ирина Романова, психолог", text)
        self.assertNotIn("Telegram ID", text)
        self.assertNotIn("/delete_me", text)
        choices = [row[0] for row in markup["inline_keyboard"]]
        self.assert_consultation_link(choices[0])
        self.assertEqual(choices[-1], {
            "text": "О статистике (необязательно)", "callback_data": "analytics:info:ig_story"
        })
        track.assert_not_called()
        save.assert_not_called()

    def test_optional_analytics_details_preserve_source_and_allow_exit(self):
        with patch.object(bot, "call"), patch.object(bot, "send") as send, patch.object(
            bot, "ensure_tracking", return_value=False
        ), patch.object(bot, "track_event") as track, patch.object(bot, "save_person") as save:
            bot.handle({"callback_query": {
                "id": "test", "message": {"chat": {"id": 99}}, "data": "analytics:info:ig_story"
            }})
            _, text, markup = send.call_args.args
            for phrase in ("Статистика выключена", "Telegram ID", "/delete_me", "ответы и баллы"):
                self.assertIn(phrase, text)
            self.assertEqual([row[0]["callback_data"] for row in markup["inline_keyboard"]],
                             ["analytics:back:ig_story", "analytics:yes:ig_story"])
            bot.handle({"callback_query": {
                "id": "test", "message": {"chat": {"id": 99}}, "data": "analytics:back:ig_story"
            }})
            self.assertEqual(send.call_args.args[2]["inline_keyboard"][-1][0]["callback_data"],
                             "analytics:info:ig_story")
        track.assert_not_called()
        save.assert_not_called()

    def test_enabled_analytics_offer_opt_out_instead_of_new_consent(self):
        with patch.object(bot, "ensure_tracking", return_value=True), patch.object(bot, "send") as send:
            bot.send_analytics_details(99, "direct")
        self.assertIn("Статистика включена", send.call_args.args[1])
        self.assertEqual(send.call_args.args[2]["inline_keyboard"][1][0]["callback_data"],
                         "analytics:no")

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
        choices = [row[0] for row in markup["inline_keyboard"]]
        self.assert_consultation_link(choices[0])
        self.assertEqual([x["callback_data"] for x in choices[3:5]], ["start:a", "start:d"])

    def test_returning_user_keeps_existing_consent_and_can_open_menu(self):
        message = {"message": {"chat": {"id": 99}, "text": "/start"}}
        with patch.dict(bot.journeys, {99: {"stage": "started"}}), patch.object(
            bot, "ensure_tracking", return_value=True
        ), patch.object(bot, "track_event") as track, patch.object(bot, "send") as send:
            bot.handle(message)
        track.assert_called_once_with(99, "start", "started")
        self.assertIn("С возвращением", send.call_args.args[1])
        self.assert_consultation_link(send.call_args.args[2]["inline_keyboard"][0][0])

    def assert_consultation_link(self, button):
        self.assertNotIn("callback_data", button)
        url = urlsplit(button["url"])
        self.assertEqual(url._replace(query="").geturl(), bot.CONTACT)
        self.assertEqual(parse_qs(url.query), {
            "text": ["Здравствуйте, Ирина! Хочу записаться на консультацию."]
        })

    def test_diagnostic_options_in_main_menu_open_internal_screens(self):
        with patch.object(bot, "send") as send:
            bot.send_menu(99)
        _, _, markup = send.call_args.args
        self.assertEqual(markup["inline_keyboard"][1:3], [
            [{"text": "Патопсихологическая диагностика", "callback_data": "diagnostic:patho"}],
            [{"text": "Интервью STIPO-R о личности", "callback_data": "diagnostic:stipo"}],
        ])

    def test_diagnostic_screen_describes_format_and_opens_generic_draft(self):
        expected = (
            ("patho", "патопсихологическую диагностику", ("восприятие", "внимание", "память", "мышление",
             "эмоциональной и волевой", "беседа и психологические задания")),
            ("stipo", "интервью STIPO-R", ("структурированное интервью", "привести примеры")),
        )
        for kind, draft_phrase, required in expected:
            with self.subTest(kind=kind), patch.object(bot, "send") as send, patch.object(
                bot, "call"
            ) as api, patch.object(bot, "track_event") as track:
                bot.handle({"callback_query": {
                    "id": "test", "message": {"chat": {"id": 99}}, "data": f"diagnostic:{kind}"
                }})
            chat, description, markup = send.call_args.args
            self.assertEqual(chat, 99)
            for phrase in required:
                self.assertIn(phrase, description)
            buttons = markup["inline_keyboard"]
            self.assertEqual(buttons[0][0]["text"], "Написать Ирине")
            url = urlsplit(buttons[0][0]["url"])
            self.assertEqual(url._replace(query="").geturl(), bot.CONTACT)
            self.assertEqual(set(parse_qs(url.query)), {"text"})
            self.assertIn(draft_phrase, parse_qs(url.query)["text"][0])
            self.assertEqual(buttons[1][0]["callback_data"], "diagnostic:back")
            api.assert_called_once_with("answerCallbackQuery", {"callback_query_id": "test"})
            track.assert_not_called()

    def test_back_from_diagnostic_details_preserves_an_existing_questionnaire(self):
        session = {"answers": [1]}
        with patch.dict(bot.sessions, {99: session}), patch.object(bot, "call"), patch.object(
            bot, "send_menu"
        ) as menu, patch.object(bot, "track_event") as track:
            bot.handle({"callback_query": {
                "id": "test", "message": {"chat": {"id": 99}}, "data": "diagnostic:back"
            }})
            self.assertEqual(bot.sessions[99], session)
        menu.assert_called_once_with(99)
        track.assert_not_called()

    def test_both_results_offer_an_editable_chat_draft_without_private_data(self):
        for kind in ("a", "d"):
            with self.subTest(kind=kind), patch.object(bot, "send") as send, patch.object(
                bot, "call"
            ) as api, patch.object(bot, "track_event"):
                bot.sessions[123] = {
                    "kind": kind, "answers": [0] * 21, "share": False, "user_id": 123
                }
                bot.result(123)
                _, text, markup = send.call_args.args
                self.assertIn("присылать баллы не обязательно", text)
                button = markup["inline_keyboard"][0][0]
                self.assertEqual(button["text"], "Обсудить результат с Ириной")
                url = urlsplit(button["url"])
                self.assertEqual(url._replace(query="").geturl(), bot.CONTACT)
                self.assertEqual(parse_qs(url.query), {
                    "text": [
                        "Здравствуйте, Ирина! Хочу обсудить результат опросника из вашего бота."
                    ]
                })
                api.assert_not_called()

    def test_urgent_guidance_has_no_consultation_prompt(self):
        answers = [0] * 21
        answers[8] = 1
        bot.sessions[123] = {"kind": "d", "answers": answers, "share": False}
        with patch.object(bot, "send") as send, patch.object(
            bot, "call"
        ) as api, patch.object(bot, "track_event"):
            bot.result(123)
        _, text, markup = send.call_args.args
        self.assertIn("обратитесь за срочной помощью", text)
        self.assertNotIn("напишите мне", text)
        self.assertEqual(
            markup["inline_keyboard"], [[{"text": "Вернуться в меню", "callback_data": "menu"}]]
        )
        api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
