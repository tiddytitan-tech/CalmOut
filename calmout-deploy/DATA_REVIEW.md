# Data review checklist (do this before showing CalmOut to testers)

People will plan real outings with this information, so every "✓ Verified" and "👥 Caregiver
report" label must be true. Claude could not open the venue websites from its sandbox, so **a
person needs to check these by hand.** It takes about 30 minutes.

When you finish an item, tick it and write today's date in `verified_date` in `data/venues.json`.
If a page no longer says it, change the item's `tier` to `unknown` (with a `next_step`) or
`ai_estimate` (only for crowds, cold, heat, background noise or smells). Then run
`python3 ../.claude/hooks/check_venues.py`.

## 1. Check the 9 official links (14 items)

Open each link on your phone. Does the page still say what CalmOut says?

### Gardens by the Bay

| ✓ | Link | What CalmOut says (item) |
|---|---|---|
| ☐ | [Quiet Morning in Flower Dome](https://www.gardensbythebay.com.sg/en/things-to-do/calendar-of-events/quiet-morning-in-flower-dome.html) | Quiet Morning sessions reduce or turn off background music (`gbtb_quiet_mornings_audio`). **This is an events page: check the sessions are still running and on which days.** If it has ended, change the item to `unknown`. |
| ☐ | [Garden Rhapsody](https://www.gardensbythebay.com.sg/en/things-to-do/calendar-of-events/garden-rhapsody.html) | Show at **7:45 PM and 8:45 PM**, about 15 minutes, loud music and pulsing lights; nothing in the afternoon; paths dark after 7 PM (`gbtb_afternoon_music_low`, `gbtb_rhapsody_evening_music`, `gbtb_rhapsody_evening_lights`, `gbtb_evening_dim_transition`). Check the times. |
| ☐ | [Cloud Forest featuring Jurassic World](https://www.gardensbythebay.com.sg/en/things-to-do/calendar-of-events/cloud-forest-featuring-jurassic-world-the-experience.html) | Flashing lights and dinosaur roars; models only, no live animals (`gbtb_jurassic_lights_optional`, `gbtb_no_live_animals`). **Also an events page: is it still on?** |
| ☐ | [Cloud Forest](https://www.gardensbythebay.com.sg/en/things-to-do/attractions/cloud-forest.html) | Misting every 2 hours (10 AM, 12, 2, 4, 6, 8 PM), about 15 minutes; cool dome (23–25°C); humid (`gbtb_cloud_forest_misting_noise`, `gbtb_mist_damp_touch`, `gbtb_dome_cold_ac`, `gbtb_humidity_outdoor`). Check the misting times and the temperature. |
| ☐ | [Flower Dome](https://www.gardensbythebay.com.sg/en/things-to-do/attractions/flower-dome.html) | Glass dome is bright in the day (`gbtb_day_no_dark`). |
| ☐ | [Amenities and services](https://www.gardensbythebay.com.sg/en/plan-your-visit/amenities-and-services.html) | Quiet spot **Heritage Gardens**: step-free paths, shaded benches, no loud speakers, open 5 AM – 2 AM (`gbtb_quiet_heritage`). |

### Northpoint City

| ✓ | Link | What CalmOut says (item) |
|---|---|---|
| ☐ | [Yishun Public Library (NLB)](https://www.nlb.gov.sg/main/visit-us/public-libraries-singapore/yishun-public-library) | Quiet spot: **11 AM – 9 PM daily, 9–11 AM self-service, closed public holidays** (`np_quiet_library`). Check the hours and that it is still in Northpoint City. |

Also check that the links in the app open the right section (some use `#:~:text=` to jump to
the words on the page).

## 2. Confirm the 3 caregiver reports

These are labelled "👥 Caregiver report" and quote numbers of families. **Only keep them if you
can point to the real reports** (messages, a survey sheet, notes from the competition).

| ✓ | Item | What it says | If you can't confirm it |
|---|---|---|---|
| ☐ | `gbtb_waterfall_background_noise` | "Reported by 6 parent visits — loudest right after Cloud Forest doors; ear defenders help." | Change to `ai_estimate` (background noise is allowed) with a one-line reason, and remove the number. |
| ☐ | `gbtb_transitions_sharp` | "Reported by 5 caregivers — pause 30 seconds outside doors…" | Change to `unknown` with a `next_step` (transitions can't be an AI estimate). |
| ☐ | `gbtb_quiet_meadow` (quiet spot) | "Shared by 4 Singapore autism families as a calm escape…" | **Remove the quiet spot.** Quiet spots must be verified or reported, never guessed. |

A good alternative: ask your first testers about these exact three things, then write the real
count.

## 3. Dates

Every `verified_date` is **2026-12-05**, which looks like one batch from the competition. After
you check each link, put the real date you checked it.

## 4. Re-check every 3 months

Shows, misting times and library hours change. Put a reminder in your calendar.
