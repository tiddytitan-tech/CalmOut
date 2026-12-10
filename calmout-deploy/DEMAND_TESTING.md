# Demand-testing kit

Goal of this round: find out **whether people would use CalmOut**, not polish features. Aim for
10–15 conversations: parents/guardians, autistic or ADHD adults, and 2–3 professionals
(therapists, teachers, NGO staff).

## Before you share the link

1. **Data:** finish [DATA_REVIEW.md](DATA_REVIEW.md).
2. **Feedback form:** make a Google Form with the questions below. Put its link in
   `CALMOUT_FEEDBACK_URL`. The app then shows "Give feedback" in the footer, at the end of the
   Visit guide and after check-in.
3. **Access code:** set `CALMOUT_ACCESS_CODE` (for example `calm-2027`) and put it in your
   invitation. Without it, anyone who finds the link can use your Gemini credit.
4. **Gemini (optional):** the app works fully offline. If you switch AI wording on, use a
   **paid-tier** key (on the free tier Google may use what people type to improve its products),
   and set a **budget alert** in Google Cloud (Billing → Budgets & alerts, e.g. S$20/month).
5. Deploy to Cloud Run with those settings (see README, "Deploy").

### Cloud Run settings

| Setting | What it does | Suggested |
|---|---|---|
| `CALMOUT_ACCESS_CODE` | Testers enter it once; it's saved on their phone | a short phrase |
| `CALMOUT_FEEDBACK_URL` | Shows "Give feedback" links (https only) | your form link |
| `GEMINI_API_KEY` | Live AI wording; leave empty for offline preview | paid-tier key, or empty |
| `CALMOUT_AI_PER_MINUTE` | AI requests per person per minute | 6 (default) |
| `CALMOUT_DAILY_AI_LIMIT` | AI requests per day; after that the offline preview is used | 300 (default) |

Usage counts (no names, no IDs) appear in Cloud Run logs as `calmout_event name=…`: profile
saved, place checked, Visit guide opened, "Too much" pressed, report added, check-in done,
feedback opened. Search the logs for `calmout_event` to count them.

## Feedback form (Google Form)

Keep it to 2 minutes. Don't ask for diagnosis, age or name.

1. Who are you planning for? (Myself / My child / Someone I support / I work with families)
2. Before an outing, how do you usually check if a place will be OK? (free text)
3. How useful was the colour check for each place? (1–5)
4. How useful was the Visit guide? (1–5)
5. Was anything confusing, worrying or wrong? (free text)
6. Would you use CalmOut before your next outing? (Yes / Maybe / No) — Why?
7. Which places in Singapore should it cover next? (free text)
8. Can we contact you for a 20-minute chat? (optional email)

## 20-minute interview script

Ask about the **last real outing** first, before showing the app. Listen more than you talk.

1. "Tell me about the last time you went somewhere new. How did you prepare?"
2. "What went well? What was hard?"
3. "Where did you look for information? What was missing?"
4. Show CalmOut. "Please plan a visit to Gardens by the Bay. Think aloud."
   Don't help unless they're stuck for more than a minute.
5. "What would you do with this information?"
6. "Is there anything here you wouldn't trust? Why?"
7. "If this existed for the places you go, how often would you use it?"
8. "Who else should I talk to?"

Write down their words, not your summary. The strongest signal is a real outing they would
plan with it soon.

## NGO outreach message

> Subject: Small pilot: helping families plan calm outings in Singapore
>
> Hello [name],
>
> I'm [your name], building **CalmOut**, a free planning aid that helps autistic and ADHD
> people, and their families, check how a place might feel (noise, crowds, lights) before
> they go, and find quiet break spots. It shows where each piece of information comes from,
> and says honestly when something isn't confirmed.
>
> It's an early demo covering Gardens by the Bay and Northpoint City. I'd value 20 minutes of
> your team's time to hear whether this would help the families you work with, and what we've
> got wrong. If it's useful, we'd love to invite a few families to try it.
>
> It runs in the browser, needs no sign-up, and keeps profiles on the person's own phone.
>
> Thank you,
> [your name] · [contact]

Organisations to approach: Autism Resource Centre (Singapore), Autism Association (Singapore),
Rainbow Centre, SG Enable, and parent support groups.

## After each round

- Count: how many would use it soon (Yes), and for which places.
- Note the 3 most common problems, and fix those before adding features.
- Ask testers to confirm or correct the 3 caregiver reports (see DATA_REVIEW.md).
