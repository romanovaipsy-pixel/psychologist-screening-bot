# Telegram screening bot

The bot offers two screening questionnaires: depressive symptoms (21 items) and anxiety (21 items). Answers are processed in memory only and are discarded after completion or `/cancel`. Sharing a result with the practitioner remains a separate, explicit choice.

## Funnel statistics

Statistics are optional. `/start` opens the main menu without requiring a decision. The optional “О статистике (необязательно)” screen explains the scope before offering consent to store the Telegram ID, first name, username (if available), campaign source, and funnel stage. Earlier activity is not backfilled when a user opts in. Only people who consent appear in the daily counts and personal lists. Records are visible to the practitioner through `/stats` and are deleted after 30 days. Users can remove their record sooner with `/delete_me` or choose “Отключить и удалить мою запись”. The database does not store test answers, scores, question text, or which questionnaire was taken. Daily event totals by source contain no Telegram identifiers.

There are no automatic notifications or messages to people who leave the funnel. Use `/stats` in the practitioner's private Telegram chat or a bound private group to see consenting users with no activity for at least 24 hours in three cohorts: started the bot but did not begin a test; began but did not finish; finished but have no confirmed booking. In the last group the list distinguishes people who pressed the booking button from those who did not. The threshold is configurable with `COHORT_HOURS`; record retention is configurable with `LEAD_RETENTION_DAYS`.

To send reports to a private Telegram group with only the practitioner and the bot, add the bot to the group and send `/bind_stats_group` there from the configured practitioner account. `/stats` sends the text report to that group; `/stats_file` sends two UTF-8 CSV files there: consenting leads and aggregate daily events. `/unbind_stats_group` returns report delivery to the practitioner's private chat. Keep the group private and limited to the practitioner and bot because the leads file contains Telegram IDs and names.

The consultation button and the invitation below a routine test result open the practitioner's Telegram chat directly, with an editable draft. The two diagnostic menu entries open separate information screens inside the bot; each has its own optional contact button with a generic enquiry draft and a way back to the menu. The diagnostic options do not administer any assessment, promise eligibility, or book an appointment. They do not send a message or include the user's score, answers, or identity in the draft. The urgent-help result keeps its urgent guidance without a consultation invitation. Telegram's direct URL buttons do not report clicks to the bot; existing booking-intent totals apply only to older callback buttons. The `/booked <Telegram_ID>` command remains a manual confirmation step. If a user chooses not to share statistics, no identifiable funnel record or event count is created. A user can remove an existing personal record via `/delete_me` or the previously displayed opt-out action; already aggregated event totals cannot be attributed to one person.

Use short source labels in Telegram deep links to compare promotion channels:

```text
https://t.me/<bot_username>?start=ig_bio
https://t.me/<bot_username>?start=ig_story
https://t.me/<bot_username>?start=qr
```

Telegram sends the source label to the bot only after the person presses Start. Direct visits that do not result in a Start action cannot be counted.

## Important before public launch

- This is a screening aid, not diagnosis or treatment. Have a qualified clinician review all copied wording, scoring, and result labels against the exact licensed version you are authorized to use.
- The depression questionnaire in this code is not verified as an exact BDI-II: its instruction uses a one-week period, while Pearson describes BDI-II as a two-week measure, and item 21 was supplied separately by the practitioner. Do not market it as a standardized BDI-II until the exact version, wording, scoring, and permission to administer it electronically are confirmed.
- The anxiety PDF's interpretation text leaves score 36 unclear. The current bot code and its unit test classify 36 as high; confirm the correct boundary with a qualified clinician before launch.
- Pearson's published Russian translations manual says no Russian/Ukraine norm groups were developed for these translations and recommends UK standards for scoring. Treat results as a starting point for conversation, not diagnosis or a calibrated severity estimate.
- Pearson's terms restrict electronic reproduction of test materials without prior written permission. Confirm permission for the bot's test text before public promotion or continued electronic administration.
- The depression questionnaire includes an item about suicide thoughts. A nonzero response triggers supportive urgent-help guidance, but this bot cannot assess imminent danger or provide crisis response. Review this text for the countries served.
- Results are sensitive health information. Result sharing is opt-in. Tell users clearly who receives the result and why; consider adding a retention/deletion policy before public use.
- A Telegram username/contact link is provided for voluntary follow-up. The bot cannot start a personal chat with a user; they must tap the link and message the practitioner.
- A new token must be stored as the environment variable `BOT_TOKEN` on your host, never committed to files or sent in chat. Revoke any previously exposed token in BotFather.

## Run locally

Python 3.10+; no third-party packages required.

macOS/Linux:

```sh
export BOT_TOKEN='paste-new-token-in-local-terminal-only'
python3 bot.py
```

Windows PowerShell:

```powershell
$env:BOT_TOKEN='paste-new-token-in-local-terminal-only'
py bot.py
```

Keep the process running. For hosting, use an always-on worker/service that supports a persistent Python process. Add `BOT_TOKEN` as a secret environment variable. The statistics database defaults to `data/bot_stats.sqlite3`; set `STATS_DB_PATH` to a persistent path on the host. `COHORT_HOURS` defaults to `24`; `LEAD_RETENTION_DAYS` defaults to `30`.

For Bothost, the included Dockerfile stores the database at `/app/data/bot_stats.sqlite3`, the platform's persistent data directory. On another Docker host, mount persistent storage at `/app/data` or set `STATS_DB_PATH` to that host's persistent path. The current bot sends no abandonment notifications.

## Uploading an archive to Bothost

The project archive should contain `bot.py`, `requirements.txt`, `Dockerfile`, and this README at its root. Choose `bot.py` as the main file in the upload flow. Bothost's archive-upload option may need to be enabled in the profile and is documented as available on Basic and Pro plans. Existing archive-based bots can receive a new archive from their dashboard; the bot token, environment variables, and `/app/data` are preserved when the code is replaced.

Commands: `/start`, `/cancel`, `/delete_me`, and practitioner-only `/stats`, `/stats_file`, `/bind_stats_group`, `/unbind_stats_group`, and `/booked <Telegram_ID>`.

## Checks

```sh
python3 -m unittest -v
```
