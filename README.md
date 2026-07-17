# UC & FF Diamond Store — Telegram Bot

Premium BGMI UC / Free Fire Diamond store bot. aiogram 3.x + SQLAlchemy (async) + PostgreSQL,
built for Railway deploy (same stack pattern as your other bots).

## What's fully built

- **Home / navigation** — reply keyboard + inline menus, every screen edits the existing
  message instead of spamming new ones (`bot/utils/messaging.py:render`).
- **Buy flow** — choose game → package/custom amount → Player ID validation → order summary
  (auto-applies VIP discount) → payment method → **coupon codes** (real validation + discount)
  → **reward points redemption** → UPI QR/ID, wallet, UTR or screenshot proof → live order
  tracking with progress bar.
- **Wallet** — balance, **add-money with full admin-approval flow** (submit UTR/screenshot →
  goes to an admin queue → approve credits the balance and notifies the buyer), transaction
  history, referral link, withdrawal request routed to admins.
- **VIP membership** — buy/renew from wallet balance, 30-day expiry tracked, automatic discount
  applied on every order while active (`bot/handlers/vip.py`).
- **Reward points** — earned automatically when an order is marked Completed
  (`config.POINTS_PER_RUPEE_SPENT`), redeemable at checkout (`config.POINTS_REDEMPTION_RATE`).
- **Referral cashback** — on a referred user's *first* completed order, the referrer is
  automatically credited `REFERRAL_BONUS_PERCENT` of that order to their wallet
  (`bot/utils/loyalty.py:award_completion_rewards`, idempotent).
- **Reviews** — buyers get a star-rating prompt after their order completes; approved reviews
  show under Reviews on the home screen (admin approval isn't wired to a UI yet — flip
  `Review.is_approved` directly for now, see Admin TODOs below).
- **Settings** — language toggle (en/hi flag only — see note below), notifications on/off flag.
- **🎨 Content Manager (NEW)** — every user-facing text/media block is now editable live from
  the admin panel, no code changes or redeploy needed:
  - **Welcome message** and **Welcome video/photo** (send a video or photo from the admin
    panel and the home screen sends it instead of plain text)
  - Offers text, FAQ, Terms & Conditions, Privacy Policy, About Us, Announcement Channel link
  - Each field has a "Reset to Default" button to revert to the built-in copy
  - Backed by a simple `BotSetting` key-value table (`bot/db/models.py`), read through
    `bot/utils/settings_store.py:get_setting()` — safe to extend with more keys later.
- **Colored buttons (NEW)** — using Telegram's Bot API 9.4 (Feb 2026) button styles, key actions
  are now colored: 🔵 blue (primary) for main CTAs, 🟢 green (success) for positive/confirm
  actions, 🔴 red (danger) for cancel/reject/destructive actions. This is a real Telegram
  platform feature (`style` field on buttons — only 3 preset colors, no custom hex or logo
  backgrounds are possible). **Requires `aiogram>=3.20`** (bumped to `3.29.1` in
  `requirements.txt`) and a reasonably up-to-date Telegram client on the user's side — very old
  app versions will just ignore the field and show default-colored buttons, which is harmless.
- **More menu** — Price List (live from the Products table), Rewards, Terms, Privacy, About Us,
  Announcement Channel — all reachable from Home → ☰ More.
- **🛡️ Admin Support Tickets (NEW)** — tickets created by users now show up in a real admin
  queue (`admin:tickets:open`) with Reply (DMs the user) and Close buttons. Previously tickets
  saved to the DB with no way for admins to see them — this was the biggest safety gap, now fixed.
- **🛡️ Admin User Search / Ban (NEW)** — find any user by Telegram ID or @username, see their
  wallet/VIP/order stats, and Ban/Unban with one tap. Banned users are blocked by the existing
  `BannedUserMiddleware`.
- **🛡️ Duplicate UTR detection (NEW)** — the same UTR can no longer be submitted twice across
  orders or wallet top-ups (screenshot-only submissions aren't de-duplicated — that would need
  image hashing, out of scope here).
- **📊 Expanded Analytics (NEW)** — dashboard now shows Today's/This Month's orders & revenue,
  Average Order Value, a rough Conversion Rate (completed orders ÷ total users), and a Top
  Customers leaderboard (`admin:top_customers`).
- **🎁 Rewards screen, Referral leaderboard (NEW)** — dedicated Rewards page explaining how
  points are earned/redeemed; referral screen now shows total earned + friend count, plus a
  public leaderboard of top referrers.
- **⚡ Flash Sale (NEW)** — admin starts a store-wide time-boxed discount (`PERCENT HOURS`,
  e.g. `20 6`), shown as a countdown banner on Home and Offers, and automatically stacks with
  VIP/coupon/points discounts at checkout. Stop it anytime from the admin panel.
- **🔧 Maintenance Mode (NEW)** — one-tap toggle in the admin panel; when on, regular users see
  a "temporarily under maintenance" message instead of the buy flow, while admins can still test
  everything normally.
- **🎰 Daily Lucky Spin (NEW)** — once every 24h, users can spin for random reward points or
  small wallet cashback (weighted prize table in `bot/handlers/gamification.py` — tune freely).
- **🧾 Order Invoice (NEW)** — a formatted, copy/forward-able receipt from any order's tracking
  screen (no PDF generation — kept as native Telegram text so it works with zero extra
  dependencies and no image-heavy processing).
- **📸🎥 Photo/Video Reviews (NEW)** — the review flow now accepts a photo or video alongside
  the star rating, not just text; they display separately (as media messages) on the Reviews
  screen.
- **🛡️ Admin Review Approval queue (NEW)** — reviews now go through `admin:reviews:pending`
  with Approve/Delete, closing the "reviews save with no moderation UI" gap from before.
- **⭐ VIP badges** — VIP status shows a 👑 badge on the profile screen (using proper
  expiry-aware `is_vip_active()`, not just the raw flag) and an "⭐VIP" tag next to VIP buyers in
  the admin pending-orders queue, so admins can prioritize them.
- **🔁 Saved Player ID** — after a successful order, your last-used Player ID per game is
  remembered; next purchase shows a "Use last ID: XXXXXXX" button so repeat buyers don't have to
  retype it.
- **Offers screen**, FAQ, support tickets, refund requests.
- **Admin panel** (`/admin`, restricted to `ADMIN_IDS`):
  - Dashboard: users, VIP count, orders, revenue, pending verifications/top-ups.
  - Pending-orders queue → Approve/Complete/Reject, DMs the buyer, triggers points +
    referral cashback + review prompt on completion.
  - **Pending wallet top-ups queue** → Approve/Reject, credits wallet on approval.
  - **Coupon creation** (`CODE PERCENT FLAT MAX_USES`).
  - **Product management** — list, toggle active/inactive, add new packages via chat command.
  - Broadcast to all non-banned users.
- **Anti-spam/rate-limiting** and **banned-user** middleware, referral deep-link capture
  (`?start=ref_CODE`).
- **DB schema**: users, products, orders, wallet_transactions, wallet_topups, coupons,
  support_tickets, reviews.

## What's still a stub / not built

Building an actual payment gateway integration and real UC/Diamond delivery automation is out
of scope for a Telegram-bot codebase — those require your PG merchant credentials and the
respective game publishers' top-up APIs (most resellers don't have official API access and
fulfill manually, same as your other platforms). Specifically NOT implemented:

- **Automatic UC/Diamond delivery** — completing an order just marks it Completed and notifies
  the buyer; you still fulfill manually via whatever supplier panel you use.
- **Automatic payment verification** — UTR/screenshot are collected and de-duplicated, but a
  human still checks and approves in the admin queue (same as PallaPay/StakeDX).
- **Language translation** — the toggle flips `User.language` and is available to branch on in
  any handler (`if db_user.language == "hi": ...`), but no Hindi strings are written yet.
- **Combo deals, streak-based rewards, dark mode** — not built (dark mode specifically can't be
  built — that's controlled by the user's Telegram client, not something a bot can set).
- **PDF invoice** — the invoice is a formatted, copyable Telegram text message, not a downloadable
  PDF file (kept dependency-free; ask if you want a real PDF via the `pdf` skill/reportlab).
- **Audit logs, data export (CSV), backup/restore** — ops/admin conveniences, not built.
- **Duplicate-payment detection is UTR-only** — a re-used screenshot (no UTR) isn't caught,
  since that needs image hashing, which is out of scope here.
- **Gift Cards** — game type exists end-to-end but no gift card products are seeded (add via
  the admin "Add Product" flow with `gift` as the GAME).

## Setup

```bash
cp .env.example .env      # fill in BOT_TOKEN, ADMIN_IDS, DATABASE_URL, UPI_ID
pip install -r requirements.txt
python main.py
```

For local testing without Postgres, leave `DATABASE_URL` unset — it defaults to a local
`store.db` SQLite file (see `bot/config.py`).

### Get your Telegram numeric ID for `ADMIN_IDS`
Message `@userinfobot` on Telegram, or run the bot once and check the logged `telegram_id`.

### UPI QR code
Upload your QR image to the bot in any chat, grab the `file_id` from the message, and set
`UPI_QR_FILE_ID` in `.env`. Until set, the bot shows the UPI ID as text instead.

### Economics knobs (all in `.env`, see `.env.example`)
- `VIP_PRICE` — ₹ per 30-day VIP membership (default 149)
- `VIP_DISCOUNT_PERCENT` — automatic discount for active VIPs (default 5%)
- `REFERRAL_BONUS_PERCENT` — cashback to referrer on referred user's first completed order (default 5%)
- `POINTS_PER_RUPEE_SPENT` — reward points earned per ₹ spent (default 0.1 = 1 point per ₹10)
- `POINTS_REDEMPTION_RATE` — ₹ value per point when redeeming (default 0.1 = 1 point = ₹0.10)

## Deploy to Railway

1. Push this repo to GitHub.
2. New Railway project → Deploy from GitHub → add a PostgreSQL plugin.
3. Set env vars from `.env.example` (Railway auto-injects `DATABASE_URL` from the Postgres
   plugin — just make sure it's the `postgresql+asyncpg://` variant, or edit `config.py`
   to rewrite the scheme if Railway gives you a plain `postgresql://` URL).
4. Railway will use `railway.json` / `Procfile` to run `python main.py` as a worker
   (no web port needed — this is a long-polling bot, not a webhook server).

## Project structure

```
main.py                       # entrypoint, router/middleware wiring, bot commands
bot/config.py                  # env-based config incl. VIP/points/referral economics
bot/db/models.py               # SQLAlchemy models
bot/db/engine.py                # engine, session, seeding, get_or_create_user
bot/keyboards/reply.py          # bottom nav
bot/keyboards/inline.py         # all inline keyboards
bot/states/flows.py             # FSM states
bot/handlers/start.py           # home, profile, orders list
bot/handlers/buy.py             # full purchase flow incl. coupons/VIP/points
bot/handlers/wallet.py          # wallet screens + top-up admin-approval flow
bot/handlers/support.py         # tickets, FAQ, refunds
bot/handlers/vip.py             # VIP purchase/renewal
bot/handlers/settings.py        # language/notification toggles, offers screen
bot/handlers/reviews.py         # post-order review capture + display
bot/handlers/admin/panel.py     # admin dashboard, order/top-up queues, coupons, products, broadcast
bot/handlers/admin/content.py   # Content Manager — edit welcome video/text/FAQ/terms/etc. live
bot/handlers/admin/moderation.py # Support ticket queue, user search, ban/unban
bot/handlers/info.py            # Price List, Terms, Privacy, About Us, Channel link screens
bot/utils/settings_store.py     # get_setting/set_setting + CONTENT_REGISTRY defaults
bot/utils/fraud.py              # duplicate UTR detection
bot/utils/messaging.py          # render() — edit-not-spam helper
bot/utils/middlewares.py        # throttling, ban check
bot/utils/user_loader.py        # injects db_user into every handler
bot/utils/wallet.py             # credit/deduct wallet, points helpers
bot/utils/coupons.py            # coupon validation + discount math
bot/utils/loyalty.py            # VIP status, points-on-completion, referral cashback
```

## Notes / things to change before going live

- Prices use `Float` for speed of prototyping — switch to `Numeric`/`Decimal` in
  `models.py` before handling real money at scale, to avoid rounding drift.
- Custom-amount pricing in `buy.py` uses a placeholder rate (`1.2`/UC, `0.75`/Diamond) —
  replace with your real margin.
- I couldn't run a live Telegram polling test in this sandbox (no network access here, and
  `aiogram`/`SQLAlchemy` aren't installed locally to import-check), so verification here is
  static: every file compiles clean (`py_compile`), every keyboard `callback_data` string is
  cross-checked against a matching handler, unused imports are cleared, and I traced the FSM
  state transitions by hand — including a real bug I caught and fixed where `pay:enter_utr`/
  `pay:upload_ss` are shared between the buy flow and the wallet top-up flow (fixed by scoping
  each to its own FSM state so aiogram routes them correctly instead of one silently shadowing
  the other). Still, test against a real bot token before pointing customers at it.

