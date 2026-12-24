# Tesla Delivery Checklist

[한국어](README_KO.md)

A personal checklist for a new Model Y, from the day of the order to one year after delivery.

> **Status: the morning job is running, and the site is deployed behind a login that only the owner can pass.** The screenshots use made-up sample data.
>
> This is an unofficial personal project. It is not affiliated with or endorsed by Tesla.

![Home and picks](docs/images/app-mac.png)

![Phone screens](docs/images/app-phones.png)

```bash
cd web && npm install && npm run dev   # sample data, http://localhost:3000
```

## Why

The official steps are easy to find. Choosing a tinting shop or a set of floor mats is not: reviews are scattered and many of them are ads. This project reads them every morning and gives one recommendation, plus whatever changed.

## Features

- Tasks in eight stages, with due dates calculated from the order and delivery dates
- One recommended tinting shop, with one backup. A shop not on the list is reported once three or more owners recommend it
- A shopping list, and news about changes to EV subsidies and taxes
- A short list of items to choose from, with the lowest price marked
- An email at 07:00, only on days when something changed or a task is due
- Delivery-day checks that work without a connection, with notes on anything that looks wrong
- A 07:30 check that retries a failed run and emails you the same day if it is still broken
- Records saved in the browser first, then synced between devices through a login-only Cloudflare Worker (the later press wins)
- A delivery-day inspection that works offline

## Source is public, data is private

![What is public and what is private](docs/images/plan-public-private.png)

The repository holds code, documents, and made-up sample data. The real checklist, shops, prices, and personal records stay out of it. A check runs over the whole history before every push.

## How it will work

![Architecture](docs/images/plan-architecture.png)

- **Morning job:** Python standard library, scheduled on a Mac
- **Website:** Next.js static site and TypeScript, on Cloudflare Workers and D1, behind a login

## Development

```bash
python3.13 -m venv venv
venv/bin/pip install -r requirements-dev.txt
git config core.hooksPath scripts/hooks
venv/bin/pytest
```

`scripts/verify.sh` runs the linter, type check, tests, and private-data check. The last one needs your own `private/blocklist.txt`: one forbidden word per line, such as your city or shop names.

The morning job reads `config.json` (search terms, shops, items, areas to look for new shops, policy news topics) and `mail.env` (Gmail app password) from `~/.cache/tesla-delivery-checklist/morning/`. It needs the [ego lite](https://lite.ego.app) browser.

```bash
venv/bin/python -m morning.run --dry-run   # check without saving or sending
venv/bin/python -m morning.mark 틴팅 완료    # tinting is booked, stop looking
venv/bin/python -m morning.mark 인도 완료    # car delivered, stop subsidy and tax news
scripts/install_launchd.sh --load          # schedule 07:00 run and 07:30 check
```

## Documents (Korean)

[SPEC](docs/SPEC.md) · [PLAN](docs/PLAN.md) · [DESIGN](docs/DESIGN.md) · [TASKS](docs/TASKS.md) · [MEASURE](docs/MEASURE.md)
