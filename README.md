# Plate · USC dining, personalized

A SwiftUI iOS capstone that compares **one selected meal** across EVK, Parkside, and USC Village. It saves preferences and one editable daily choice locally, asks five fixed questions, and uses Clef-flash (or Jev) through a Python backend. Independent student project; not affiliated with USC.

## Run in Xcode (simulator)

Requirements: macOS, Xcode 15+ with an iOS 17+ simulator runtime, Python 3.9+. No Python packages or Swift dependencies are required.

1. Clone this private repository using your GitHub account.
2. In the repository root, copy `.env.example` to `.env` and set your Cloudflare account ID and Workers AI token. The local checkout used during development is already configured. `.env` is ignored by Git.
3. Run `python3 backend/server.py` from the repository root. Leave Terminal running.
4. Open **`ios/Plate.xcodeproj`**, select the **Plate** scheme and an iPhone simulator, then press **⌘R**.
5. The app defaults to `http://127.0.0.1:8765`. Answer five questions (or skip), then choose a meal. Four are tap-only; ethnicity is an optional text field.

For credential-free UI testing, run `PLATE_MODE=demo python3 backend/server.py`. Demo mode uses labeled sample menus and a deterministic test scorer, not live AI. Restart the server to change modes. Demo choices share the same local daily record and can be changed; use a fresh simulator installation if you need a separate clean demo profile.

## Run on your iPhone

1. Connect your iPhone to your Mac. In Xcode → Settings → Accounts, add your Apple Account.
2. In Plate target → Signing & Capabilities, choose your **Personal Team** or developer team. Change the bundle identifier if Xcode reports it is unavailable.
3. Select the connected iPhone as the run destination. Follow Xcode's pairing/trust prompts; enable Developer Mode on the phone if requested, then press ⌘R. A paid developer membership is not required for personal device testing; free provisioning has restrictions and may require periodic re-signing.
4. Put your Mac and iPhone on the **same trusted Wi-Fi network**. In `.env`, set `PLATE_ACCESS_TOKEN` to a long random value (generate one with `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`). This is a separate backend password, not your Cloudflare token.
5. Restart the backend with `python3 backend/server.py --lan`. Allow incoming Python connections if macOS asks. The server now listens on your local network; do not expose it to the public internet.
6. Find your Mac's Wi-Fi IP address in System Settings → Wi-Fi → Details → TCP/IP. In Plate → Preferences → Backend settings (or the network icon during onboarding), set `http://YOUR_MAC_IP:8765` and enter the matching `PLATE_ACCESS_TOKEN`. Accept the app's local-network prompt.
7. Your Mac and the backend must remain running. A phone's `127.0.0.1` refers to the phone itself, so it will not reach your Mac.

Debug builds permit HTTP for local development. Release builds require secure connections except for Apple's local-network exception. Remote hosting needs HTTPS, proper authentication/rate limiting, and a production server; this local development server is not a public deployment.

Apple setup reference: https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices

## Switch to Jev later

In `.env`, set `DECISION_PROVIDER=jev` and `TYPESAFE_API_KEY=...`, then restart the backend. No app changes are needed. `backend/providers.py` converts provider-specific envelopes into the same choice contract. Traces identify the provider/model; prediction caches are provider-specific. Re-run evaluations after switching. Jev's adapter is contract-tested; a live Jev key was not available for verification.

## Behavior and data

- Three hall cards include full menus, missing-data states, and option probabilities (not the provider's separate confidence statistic).
- Tap the date above the meal buttons to browse another day's menus. The clock beside it always shows current Los Angeles time (PT), updating every 30 seconds. Choices can be saved only for today; other dates are for browsing.
- The selected weekday appears above the date. Beneath it, a green dot and **Open** means at least one hall is currently open; a red dot and **Closed** means all three are closed. This status refers to now even while browsing another date, and uses actual opening intervals (including overnight carryover), not merely published menus. Unverified hours are labeled **Hours unavailable**.
- Meal buttons are green when at least one hall has a menu and the meal has not ended at every eligible hall, muted red when menus are absent or the meal has ended, and neutral while availability is unknown. Every meal remains tappable; an outline identifies the selected meal. Past dates are expired; future dates are not. Availability checks use USC's cached daily menus without AI calls.
- Time cutoffs combine standard meal periods (breakfast through 11 a.m.; lunch/brunch through 4 p.m.; dinner thereafter) with date-specific hall opening/closing intervals from [USC hours](https://hospitality.usc.edu/hours-of-operation/). Boundaries follow the [USC FAQ](https://hospitality.usc.edu/frequently-asked-questions/); brunch is treated as the combined breakfast/lunch period, consistent with the [USC Housing guide](https://housing.usc.edu/wp-content/uploads/2024/06/CheckInGuide_Undergraduate_2024-Fall_FNL-Web.pdf). The hours page overrides regular schedules with its dated exceptions; no closing time is invented if the schedule cannot be verified. A green future meal means it can still be planned, not that service has started. The hours page is cached for five minutes and rechecked when menus refresh.
- Probabilities appear on each card as soon as predictions load. Votes record whether predictions were visible; these votes are excluded from blind preference evaluation.
- Expand **Full menu** to see every dish. Tap the card or its menu contents to collapse it; the dropdown and voting button keep their own actions.
- Cards highlight a themed bar from the published menu, prioritizing Hot Line, Bistro, then Grill. Everyday salad, deli, and waffle bars are excluded from this highlight. If no themed bar is found, the card says **No specials**. The full menu keeps every station and dish together.
- Choices save immediately without a confirmation dialog. Tapping another hall replaces the saved choice for the Los Angeles calendar date, including its meal, menus, and trace ID. There is one editable record per day, across meals and app restarts. This is local single-device storage, not a tamper-proof multi-user service.
- Meal changes clear prior results; date/meal validation and request-generation checks reject stale responses.
- Food answers are stored as explicit preferences. Preferences shows your answers and lets you retake the five questions without clearing choices. The extra-preference, tentative-inference and connection sections have been removed.
- The most recent five **earlier** votes supply memory; same-day and future votes are excluded. Each historical/current menu is limited to 25 dish names in model context to bound costs. Full menus remain visible and saved locally. This truncation is a known quality tradeoff.
- Missing model output never becomes an invented fallback prediction. Valid menus remain usable for voting.
- Choices store the hall, date, meal, menus, trace ID, live/demo mode, and prediction-visibility flag. They do not store predicted probabilities or a copy of the preference profile. Legacy copies of those two fields are removed on load. The current preference profile remains saved separately.
- Preferences and votes are in Application Support/Plate/state.json. A corrupt file is preserved and blocks further writes. To recover, stop the app and restore a valid backup of that file; deleting the app removes local data. JSON export is available in Your choices.
- The backend keeps timestamped JSON traces under `logs/` (Git-ignored), with context, instructions, outputs, failures, latency, and usage. These can contain personal food preferences; inspect before sharing. Credentials never enter traces or the app. The optional backend access token uses iOS Keychain.
- Dish labels are menu information, not allergy or nutrition advice.

## Tests and evidence

```sh
./scripts/test.sh
xcodebuild -project ios/Plate.xcodeproj -scheme Plate -configuration Debug \
  -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath .build build
python3 tests/run_baseline.py
```

The first command runs deterministic backend tests and a compiled Swift test for persistence, choice replacement, date boundaries, and response validation. The last command makes real provider calls on **synthetic menus**, writes eight baseline cases and sanitized synthetic traces into `docs/evidence/baseline/`, and requires valid credentials. These tests do not prove real preference accuracy or replace hands-on UI testing.

The initial functional version is tagged `baseline-v0.1`. See `docs/VALIDATION.md` for actual results and remaining checks. Two genuine workflow experiments and their before/after results are included. Real preference-quality experiments remain pending collection of blind choices; no user-study results are invented.

## Files

- `ios/Plate/`: SwiftUI screens, local models/storage, async networking.
- `backend/`: USC API normalization, provider adapters, fixed five-question onboarding, full meal-specific history context, tracing, local HTTP server.
- `tests/`: deterministic tests and live synthetic baseline cases.
- `scripts/generate_project.py`: reproducible dependency-free Xcode project generator.

Architecture: SwiftUI → local profile/history → Python backend → USC menus + Cloudflare/Jev → validated probabilities → daily vote → local memory for later dates.

## Story photos (optional, local OCR)

This workflow imports PNG/JPEG stories supplied by an operator. It does not log into Instagram or automatically fetch stories. No additional paid AI key is required. PaddleOCR runs locally; the first run downloads model weights. OCR dependencies are isolated from the normal backend:

```sh
python3 -m venv .venv-ocr
.venv-ocr/bin/python -m pip install -r requirements-ocr.txt
.venv-ocr/bin/python scripts/story_photos.py import /absolute/path/story.png --hall evk
```

The importer searches the local USC menu archive by default. Add `--menu-date YYYY-MM-DD` to fetch and compare a specific official menu date, and `--source-url URL` to retain attribution. Only set `--served-date YYYY-MM-DD` when the original serving date is known; text such as “today 8/17” does not establish the year. Missing dates remain unknown. Duplicate image bytes return the existing record without rerunning OCR.

Every import is **pending**, even when a title matches exactly. Inspect the extracted text, photo, hall, and menu candidates before approving a match. Ranking scores measure title-word overlap, not calibrated confidence. Multiple hall names, unrelated images, or no matching archived menu need operator review. To compare another date or approve a verified candidate:

```sh
python3 scripts/story_photos.py review STORY_ID
python3 scripts/story_photos.py match STORY_ID --menu-date YYYY-MM-DD --hall evk
python3 scripts/story_photos.py approve STORY_ID --candidate 0
```

Records and original images live in Git-ignored `data/story-library`; OCR weights live in `data/ocr-cache`. Approval is a local operator action. The normal Python backend can serve approved images without the OCR dependencies. Pending images are never served to the app. Existing backend access-token protection applies to image downloads too.

The app displays a reviewed photo only when the hall, normalized specialty, and full associated station dish set match. A repeated bar name alone is insufficient. Photos are labeled **Previous serving**, with the original serving date if known; matching a menu date never silently supplies the photo's date. If menu wording or sides change, the conservative matcher may omit a valid photo until reviewed against that menu. This first version reads image text; it does not recognize unlabeled food by appearance.

API references: https://developers.cloudflare.com/workers-ai/models/clef-flash/ and https://docs.typesafe.ai/primitives/choice

## Five-question onboarding

The fixed order is spice, seafood, meat/plant-based preference, optional ethnicity,
and cooking style. Food questions each have three buttons. The ethnicity question
is exactly “What is your ethnicity?” with a text field, Continue and Skip. Ethnicity
is stored separately on the phone and stripped from backend requests; the server
receives only a skip marker for that step. It is never a food-prediction input.
No model calls or historical menu fetches are required for this fixed flow.

Restart the backend, rebuild with ⌘R, then use Preferences → Retake the five
questions. Existing choices remain intact. Connection setup remains available
from onboarding/the home connection flow, rather than a Preferences section.

### Featured-special images
In live mode, a card can show a photo only when it has a featured non-staple bar
(Hot Line, then Bistro, then Grill, matching the card title). Only the items after
that heading, up to the next bar/uppercase heading or station boundary, are used.
Salad/deli/waffle bars do not count. No special means no image, even a saved photo.
An approved matching historical photo takes priority over an AI illustration.

When no real photo matches, the backend prepares a FLUX.1 Schnell prompt using
only that special's item list. The iOS image request triggers generation separately
from recommendations. It uses the existing Cloudflare account/token, four steps,
and labels the result **AI-generated illustration**. Demo mode never generates.
Images/specifications are stored in ignored `data/special-images/` on the backend
machine (not yet hosted cloud storage). A content hash of the bar, ingredients,
model and prompt version enables reuse across repeated dates and users. Changed
ingredients get a new image. No personal preferences/history enter the prompt.
Concurrent requests are serialized to prevent duplicate generations; failures
cool down for five minutes and leave the card usable without an image. Image
routes use the same optional backend access-token authentication as recommendations.
The model may still imperfectly depict dishes; these are illustrative, not evidence
of actual servings. No Instagram monitoring or OCR automation was added.

Choice history now retains `savedProbability`, the original probability for the
selected hall only, so the shared card can display its percentage and progress bar.
Older choices recover that value via `/saved-probability` using their trace ID,
date, meal and hall; the endpoint returns only that number, not trace inputs.
If the original trace is absent, no historical probability is invented or rerun.

### Complete prediction history
The backend retrieves synced user history from SQLite. Predictions use all choices strictly before
the target date, with no choice-count or dish-count cap. Each comparison includes
only menu snapshots matching its own recorded date and meal (breakfast, brunch,
lunch or dinner); today's request likewise uses only its selected meal. Station
headings, all dish names and all dietary labels are retained. Photos and prior
probabilities are not prediction inputs. No summaries are generated.
The recommendation endpoint no longer imposes its previous 500 KB body cap.
Provider context limits and network timeouts still apply; errors do not trigger
silent history truncation. The phone retains a local cache and uploads changed records; prediction requests send only date and meal after sync.

## Historical menus and resumable preference comparisons

Run `python3 scripts/archive_menus.py --days 30` from the repository root to archive
the preceding 30 complete Los Angeles dates. `--through YYYY-MM-DD` pins the end
date. The backend stores the archive in ignored `data/menus.sqlite3`:

- `menu_contents`: one content-hashed copy of each unique station/dish/label menu.
- `days`: one row per calendar date.
- `meal_periods`: one breakfast/brunch/lunch/dinner category per day.
- `meal_options`: up to three hall options per period, referencing unique menu content
  with explicit availability; missing menus have no content reference.

The old occurrence table migrates automatically and transactionally, with a
`data/menus.pre-days.sqlite3` backup created before migration. The current archive
has 30 days, 120 meal periods, 360 hall-option records and 228 unique menus.
Foreign keys and uniqueness constraints prevent duplicate categories or hall slots.

Repeated menus share content records across dates/halls/meals. Date/meal associations
are retained. Missing menus are recorded as missing, never fabricated; failed/stale
fetches are reported and can be retried by rerunning the script. This file must be
preserved on the backend disk and is not committed to GitHub. A fetch report is
stored in `data/menu-archive-report.json`.

The initial archive covers **November 6–December 5, 2026**: 90 hall-days fetched
without errors, 360 date/hall/meal occurrences, 243 available occurrences, and 228
unique menu contents. There are 81 distinct comparisons with all three halls.
Each comparison uses a single historical date and meal category. Identical food
lineups are not shown twice, even if they repeat on another date.

Onboarding now consists of five preference questions followed by ten historical
menu comparisons. **Skip for now** is always available; **Preferences → Resume
onboarding** continues from saved progress. Completed answers are written to disk
before the next question is loaded. Existing users can resume to add the ten
comparisons without losing their daily choices or preference answers.

**Preferences → Help improve your recommendations → Choose between past menus**
always remains available after onboarding. It offers three menus per round and
allows additional comparisons beyond ten. Done closes this screen without losing
answers. If the archive is exhausted, the app says so instead of repeating menus.

Comparison answers are stored separately from actual daily choices in the local cache and backend user database,
and included in prediction history with `source: historical-comparison`. The model
is told these are hypothetical preferences, not records of actual dining visits.
User preferences and choice snapshots now sync to ignored `data/users.sqlite3`. Ethnicity remains local and excluded from sync and prediction requests.

Historical comparisons also offer **Neither** (“None of these menus appeals to
me”). This saves the full comparison with `hall: none` and counts as an answered
round, unlike Skip for now, which pauses without creating feedback. The model
receives it as explicit non-selection, not an inferred dislike of every ingredient.

## Backend user history (MVP)

The app automatically migrates existing food preferences, onboarding progress, daily
choices, practice comparisons, and display menu snapshots to `data/users.sqlite3`.
`users` stores the food profile and progress; `user_choices` stores individual daily
or practice records. Daily choices are unique per user/date, and practice choices
per user/comparison. Replacing a choice is an upsert, not an additional vote.

The device keeps its local cache for offline viewing and pending edits.
Changes are saved locally first, then uploaded asynchronously. Prediction refresh
waits for pending sync before sending only `{date, meal}` to `/recommend`; the server
retrieves the complete history. On first launch of a process, `/user/state` hydrates
the cache and merges unsynced local changes. `Preferences → Saved choices` shows
sync status and offers Retry sync. Failed uploads retain pending changes. No silent
history truncation or fallback to an empty user profile occurs.

A random installation credential is kept in Keychain, scoped to the
backend URL, and sent as `X-Plate-User-Token`. SQLite stores only its SHA-256 digest
as the user key; credentials never enter JSON traces or exports. `/user/state` and
`/user/sync` require this credential. The optional LAN access token is a
separate server-wide gate. Keep the server on loopback or your trusted development
LAN; use HTTPS and production authentication before public hosting. This is not a
login system: another phone gets a separate history, and losing the credential
means the app cannot recover that remote history. Changing the backend URL uses a
separate credential and migrates the local cache to that backend.

The SQLite file is on the backend computer, not a hosted cloud service. Back it up
with the menu archive. Remote storage does not reduce model input tokens: Clef
still receives all eligible feedback and each comparison's date/meal-scoped menus.
Legacy inline `/recommend` requests remain supported for older builds and experiments.

Experiment results and limitations: `docs/evidence/remote-history/results.json`.
Reproduce with `scripts/evaluate_remote_history.py --state LOCAL_STATE_JSON
--trace LOCAL_TRACE_JSON --output OUTPUT_JSON` (keep personal inputs private).

Simulator migration uses Keychain: run a normal signed simulator build (as above),
not `CODE_SIGNING_ALLOWED=NO`. Xcode supplies local simulator signing automatically.
