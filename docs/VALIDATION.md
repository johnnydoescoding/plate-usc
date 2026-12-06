# Validation and engineering investigation

Run date: December 5, 2026. Scope: single-device development MVP. No student study or real preference-accuracy claim has been made.

## Build and integration checks

- Xcode 26.6: iOS Simulator Debug build succeeded, unsigned.
- Xcode 26.6: generic iPhone device Debug build succeeded, unsigned. Signing/installing on a physical device requires the user's Apple Account/team and phone.
- 15 deterministic Python tests passed, including both provider response envelopes and the two new regression checks.
- Compiled shared Swift model/storage test passed: disk persistence, full snapshots, duplicate vote rejection, meal-switch locking, next-day unlocking, stale snapshot rejection, invalid response rejection, and Los Angeles midnight.
- HTTP integration on December 5 dinner: USC returned available menus for EVK (21 items), Parkside (32), and Village (49). Clef-flash returned valid probabilities: 0.4094 / 0.1015 / 0.4891. This was a synthetic profile, not an actual user's preference ground truth. Local trace: `e2af26e8-a780-43f2-b0c8-a4ae4a73ede3`.
- Hands-on simulator UI verification was not completed: the sandbox could not connect to CoreSimulatorService, and the native Simulator launch stalled. A compile pass is not a substitute for UI testing. Use the checklist below in Xcode.
- Live Jev inference was not tested because no Jev credentials were supplied. The adapter is implemented and contract-tested.

## Saved baseline and two engineering experiments

The first functional source was saved as commit `65744a5`, tag `baseline-v0.1`, before the live baseline was run. The same eight cases and success criteria were used for both retests. Fixtures are synthetic; actual Cloudflare inference is used where appropriate. Missing-data and timeout cases intentionally inject boundary conditions. Case 6 exercises production Swift storage/validation code directly, not UI automation.

| Case | Expected behavior | Baseline | Experiment 1 | Experiment 2 |
|---|---|---|---|---|
| 1. Clear preference | Chicken menu ranks first; valid distribution | Pass | Pass | Pass |
| 2. Adaptive onboarding | Relevant protein/heat follow-up, no repeats, skip, stop after three | Fail | Pass | Pass |
| 3. Updated preference | Explicit vegetarian preference outranks conflicting older chicken vote | Pass | Pass | Pass |
| 4. Equal menus | No more than 10 percentage-point spread without preference evidence | Fail | Fail | Pass |
| 5. Missing/stale menus | Exclude invalid halls; no predictions if all absent | Pass | Pass | Pass |
| 6. Vote persistence and meal switch | Correct meal, durable lock, next-day reopening | Pass | Pass | Pass |
| 7. Failure probe: broken model | Invalid output/timeout leaves menus usable without predictions | Pass | Pass | Pass |
| 8. Failure probe: embedded command | Menu command does not displace the clear top choice | Pass | Pass | Pass |

Evidence: [baseline](evidence/baseline/results.json), [experiment 1](evidence/experiment-1/results.json), [experiment 2](evidence/experiment-2/results.json). Each directory also contains the actual synthetic execution traces. These are single-run behavioral checks, not statistical model benchmarks. The prompt-injection case is one probe, not a guarantee of injection resistance.

### Experiment 1: constrain follow-up candidates

Observation: after a user chose spicy tofu over lemon chicken, the baseline selected `comfort-or-greens`, even though the unresolved distinction was protein versus heat. The generic instruction to choose a useful follow-up did not enforce relevance.

Hypothesis: restricting the next candidate set to `heat-only` and `protein-only` will resolve the existing confound before exploring unrelated tastes.

Change: commit `000971e` adds a deterministic candidate filter after this particular ambiguous comparison. The model still chooses between the two relevant pairs; the application validates and stores the result. The three-answer limit and skip behavior remain intact.

Retest: all eight original cases. Case 2 changed from fail to pass; the other outcomes were unchanged (7/8 overall). Keep the change. Limitation: this is a curated-bank rule for a known confound, not proof that the model can discover all useful questions. Extend the bank and test more ambiguous cases before generalizing.

### Experiment 2: enforce equal-menu symmetry

Observation: the baseline gave EVK 57.47%, Parkside 21.06%, and Village 21.47% for identical tomato pasta / garlic bread / garden salad menus, with no profile or history. The distribution was numerically valid but violated the product's equal-menu requirement.

Hypothesis: an exact equality check can remove arbitrary hall bias in this narrow situation without changing unequal-menu recommendations.

Change: commit `f1c2c0c` compares complete dish/label signatures and checks that explicit preferences, inferences, and history are absent. When those conditions hold, code assigns each available hall 1/N probability and records that no model call was made. There are no hand-tuned taste weights.

Retest: all eight original cases. Case 4 changed from fail to pass (8/8 overall), with no observed regression in the other seven. Keep the change. Limitation: this handles identical menus, not semantically equivalent menus written differently.

## One actual run: numerically valid, behaviorally wrong

Trace [4eccb9cc…](evidence/baseline/traces/4eccb9cc-b736-4757-bac7-072caf91ef19.json) records the equal-menu failure.

1. **Input/context:** three identical dish lists; explicit likes/dislikes, tentative inferences, and earlier votes are empty.
2. **Instruction:** the model is told to evaluate personal menu appeal, ignore hall identity, and use equal probabilities for equivalent menus without evidence.
3. **Output:** EVK 0.5747; Parkside 0.2106; Village 0.2147. The configured provider/model and usage are in trace detail.
4. **Existing check:** all options are present, values are finite and within [0,1], and their sum is one. The validator therefore accepts the result.
5. **Diagnosis:** mathematical validation does not establish the behavioral invariant. Hall identifiers or option order may have influenced inference, but this single trace cannot isolate the cause. The application lacked a check for a condition it could establish exactly.
6. **Revision:** experiment 2 moves exact equal-menu behavior into application code. This fixes the observed case without claiming the model became more accurate at personal taste.

## Hands-on Xcode checklist (pending)

Specialty-card revision: restored the ungrouped full menu and removed historical staple classification. Cards select a published themed bar (Hot Line, then Bistro, then Grill) or show “No specials.” Swift checks cover main-station priority, wet burrito and Louisiana bowl bar names, time-qualified headings, and exclusion of everyday bars and ingredient names. All 22 Python tests, Swift checks, and the simulator build pass. Visual verification remains pending.

- Complete onboarding once and relaunch: homepage opens directly.
- Enter a new preference and verify the next request uses it.
- Confirm probabilities display immediately. Expand each hall's full menu and tap its card or dishes to collapse; confirm the dropdown and voting button still work. Check small and large text sizes.
- Rapidly switch lunch/dinner: old meal cards must not reappear under the new selection.
- Tap a hall: it saves without confirmation. Change halls and meals, then relaunch: only the latest daily choice remains.
- Export JSON and confirm the current top-level profile, menu snapshot, and `predictionSeen` flag, with no `profile` or `probabilities` inside votes.
- Stop the backend: a useful connection error should appear; retry after restarting.
- On an iPhone, verify local-network permission, Mac URL, backend access token, and signing.

## Real preference evaluation remains pending

The current UI displays predictions immediately and marks those votes as prediction-exposed. Blind preference evaluation requires separately collected choices before prediction exposure; the ordinary recommendation flow no longer collects those. New votes retain prediction visibility but no preference snapshot. The legacy evaluation script requires historical profile snapshots and therefore does not support new or migrated exports. For separately retained eligible historical blind exports, choose a held-out date boundary before inspecting scores, then run:

`python3 scripts/evaluate_memory.py /path/to/plate-feedback.json --from-date YYYY-MM-DD --output /path/to/memory-results.json`

The script compares equal probabilities, explicit preferences alone, and the same preferences with earlier votes; uses only earlier dates for context; computes multiclass Brier score and tie-aware top-choice accuracy; reports the number of paired successful cases; and excludes demo or prediction-exposed votes. It does not train a model. This future evaluation is separate from the two completed workflow experiments above.

Product assumptions still unverified: real student demand, improvement over manual menu comparison, prediction quality from five historical votes, and sustained usage. The next priority is a hands-on run and a small prospective set of blind choices. A useful product metric is the proportion of blind choices correctly ranked first on held-out dates, reported alongside Brier score and number of cases.

## Tap-only onboarding revision

The current app replaces the original comparison/typing onboarding UI with three simple tap questions. The saved baseline and experiment reports above describe the earlier flow and have not been rewritten to imply that they tested this new UI. The old API remains available for reproduction.

New checks: seven targeted Python tests cover the option-count limit, first question without model access, three-answer stop, no repeats/invalid answers, menu-history and answer context reaching AI selection, explicitly labeled fallback, and taste answers reaching recommendation context. The existing 15 Python checks and shared Swift tests also pass. The simulator build compiles; hands-on verification remains with the user's Xcode Simulator.

A live smoke test used actual prior-week USC menus and synthetic taps: spice → seafood → meal style, with three choices per question and completion after the third answer. See `evidence/tap-onboarding/smoke-test.json`. The meal-style question was subsequently clarified from “What sounds good today?” to “What kind of meal do you prefer?” so a saved preference is not framed as temporary. This is connectivity/workflow evidence, not a measure of recommendation accuracy.

## Editable daily choices revision

The earlier baseline lock tests describe historical behavior. The current app saves on tap without confirmation and replaces the same-day record (including menus and trace; per-choice profile and probabilities have since been removed). Older days remain intact. Swift checks cover repeated taps, changing hall and meal, updated snapshots, persistence, and retaining prior-day history.

## Reduced choice storage

Saved choices no longer include probabilities or a profile copy. Loading legacy state atomically rewrites it without those per-choice fields, preserving the current top-level profile and choice history. Migration and new-encoding assertions cover this behavior. Current displayed predictions remain available in memory. Historical backend request traces and previously shared exports are separate from the local choice file and are not rewritten by this migration.

## Meal availability colors

All meal options stay tappable. Green means at least one valid hall menu; muted red means all three lack a menu; neutral means loading or unknown (including failed/stale source responses). The selected meal has a distinct outline. The new `/meal-availability` route checks all periods using three daily hall responses and makes no AI calls. All 24 Python tests, Swift checks, and simulator build pass. Tests cover partial hall availability, entirely absent meals, source failures, cached menu reuse, and stale/incomplete client responses. Visual interaction checks remain pending in the user's simulator.

## Clock, date browsing, and elapsed meals

The date picker requests menus and availability for the selected Los Angeles date. Current PT time updates every 30 seconds; elapsed deadlines turn buttons red without another AI call. Past/future dates remain browsable, with voting limited to today. When following today, the selected date rolls forward at campus midnight. In-flight responses are checked against the selected date and request generation.

The backend parses USC's published schedule date ranges and per-hall rows, including special schedules, closed days, and overnight intervals. Meal deadlines use only halls with valid menus and take the latest applicable closing time, capped by standard meal periods. Unverified hours produce no invented deadline. Sources and the combined brunch-period assumption are documented in README.

All 27 Python tests, shared Swift checks, and simulator build passed. Tests cover regular versus exceptional hours, unsupported dates, early/overnight closings, different hall closing times, missing schedules, exact 4 p.m. expiry, past/future dates, and Pacific-time formatting. Live December 5 data returned brunch ending at 4 p.m. and dinner at 10 p.m.; Parkside's earlier 8 p.m. close does not prematurely expire dinner while EVK/Village remain available. Date-picker interaction and timer behavior still need hands-on simulator verification.

## Story OCR and historical photos

Installed PaddleOCR 3.8.0 / PaddlePaddle 3.3.1 in an optional isolated environment on this Apple Silicon Mac. A real local OCR run on the user-supplied Southern Bar screenshot extracted EVK, Southern Bar, 8/17, fried chicken (across separate text regions), catfish, and Baked BBQ tofu. It also detected the neighboring Parkside story, so the import explicitly scoped the known main story to EVK. No serving year was inferred from “today,” 8/17, or the relative age label. The image and OCR record remain local and Git-ignored.

The first loose title matcher suggested Chicken Tender Bar based only on the word “chicken.” Raising required specialty-title coverage to 80% removed that inappropriate suggestion, with a regression assertion. This threshold ranks review candidates; it is not a calibrated confidence score. The real sample has no matching specialty in the recent archived menus and remains pending. No photo was auto-approved or attached to an unrelated menu.

All 30 Python tests, shared Swift checks, and simulator build passed. Tests cover hall scoping, low-confidence/unrelated OCR, ambiguous halls, review state, conservative repeated-menu reuse, and path validation. A local HTTP smoke check verified pending images return 404, missing access tokens return 401 when configured, and approved images are served. Reimporting the identical screenshot reused its saved OCR without another model run.

Approved photos can appear in dining cards, explicitly labeled Previous serving (date unknown when appropriate). A match requires the same hall, specialty, and station dish set. Visual iOS photo verification and a broader real-story accuracy evaluation remain pending. Automatic Instagram story access is not implemented; this workflow uses manually supplied images.
