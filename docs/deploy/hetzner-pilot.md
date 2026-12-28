# Pilot server on Hetzner — how it is built and run

Approved by the user on 2026-11-21 ("يلا عاوز ابدا اشتغل علي سيرفر وارفع الموقع علي سيرفر").
The server address, passwords and the domain live only on the server (`/opt/odoo4u/.env`,
`/opt/odoo4u/config/odoo.conf`, both `chmod 600`) and in the owner's Hetzner account, never here
(this repository is public).

## Server
- Hetzner Cloud, project "4U Odoo", server `4u-odoo-pilot`: x86, 4 vCPU, 8 GB RAM, Ubuntu 24.04,
  Falkenstein. Hetzner **Backups on** (a daily image of the whole server, kept 7).
- Hetzner Firewall `4u-odoo-fw`: inbound TCP 22, 80, 443 and ICMP only.
- SSH: key only (`/etc/ssh/sshd_config.d/10-4u-hardening.conf`), the key is on the owner's PC
  (`~/.ssh/id_ed25519_4u_hetzner`). fail2ban on sshd. Daily security updates (unattended-upgrades,
  no automatic reboot). 4 GB swap. Time zone Asia/Dubai.
- Docker Engine + Compose plugin from Docker's apt repo; PowerShell 7 from Microsoft's repo, so
  `scripts/*.ps1` run unchanged. Docker logs rotate (20 MB x 5).

## The application (`/opt/odoo4u`, a clone of this repository with its OCA submodules)
- `.env`: `DB_PASSWORD` (random), `COMPOSE_FILE=compose.yaml:compose.prod.yaml`, `ODOO_DOMAIN`.
- `config/odoo.conf` from `config/odoo.prod.conf.example` with a random `admin_passwd`; owned by
  the container's odoo user (uid 100), `chmod 600`.
- `compose.prod.yaml` on top of `compose.yaml`: restart always, no Mailpit, Caddy in front with
  HTTPS (Let's Encrypt, renewed by itself). Odoo itself listens on 127.0.0.1 only.
- One database, `odoo4u`, built with `scripts/create-db.ps1` (no demo data, no test users), no
  Database Manager on the internet (`list_db = False`, `dbfilter = ^odoo4u$`).

- Settings in the database (not in Git, set once on the server):
  - `report.url = http://localhost:8069`, so wkhtmltopdf fetches the report CSS and logo from
    Odoo inside the container, not through the internet.
  - Company logo and report colors (primary #1A1A1A, secondary #8C7000, a readable dark gold of
    the logo's #FFDE59); the logo file is kept in `private/branding/` (git-ignored).
  - Attendance (`hr_attendance`, 2026-12-26) on `odoo4u` and `focus`: no check-in from the Odoo bar, extra hours count
    only once approved; the Accountant role manages it (`x4u_roles` 18.0.1.0.14).
    The device's monthly file: Attendances > Upload Fingerprint File (`x4u_attendance`); after installing it, set the
    name on the device and Extra Hours Counted on the employees (Settings tab).
  - No free sign-up from the login page: `x4u_roles` 18.0.1.0.9 sets
    `auth_signup.invitation_scope = b2b` (Odoo's `auth_signup` opens b2c when it installs).

## Training database (2026-11-23, gone)
- **Gone**: dropped before 2026-11-27 09:03 UTC; the user, 2026-11-28: no training any more, the
  pilot only. `dbfilter = ^odoo4u$`, `list_db = False` back that day (the previous `odoo.conf` in
  `backups/odoo.conf-before-20261128`, chmod 600); its last dump is
  `backups/odoo4u_training-20261124-113455`. The steps below only if it is ever wanted again.
- `odoo4u_training`: a copy of `odoo4u` (same users, passwords, look) + `scripts/training_data.py`
  (3 generators 100/250/500 kVA with Open/Canopy and AQT/Leroy-Somer variants, their parts,
  3 vendors, 3 customers, starting stock with serials, all "(Training)" / `TR-`). The navbar and
  the Home page say "Training" (`x4u_theme.environment_label`). The script refuses any database
  whose name does not end in `_training`.
- The login page lists both (`list_db = True`, `dbfilter = ^odoo4u(_training)?$`); Caddy blocks
  the Database Manager pages and `/xmlrpc`, `/jsonrpc` (deploy/Caddyfile).
- Not in the nightly backup. Start again from the pilot (on the server, `cd /opt/odoo4u`):
```bash
deploy/backup-daily.sh </dev/null                      # odoo4u
docker compose stop web                                # a template needs no open connection
docker compose exec -T db dropdb -U odoo --if-exists odoo4u_training
docker compose exec -T db createdb -U odoo -T odoo4u odoo4u_training
docker compose start web
docker compose exec -T web rm -rf /var/lib/odoo/filestore/odoo4u_training
docker compose exec -T web cp -a /var/lib/odoo/filestore/odoo4u /var/lib/odoo/filestore/odoo4u_training
docker compose run --rm -T web odoo shell -d odoo4u_training --no-http < scripts/training_data.py
docker compose run --rm -T web odoo shell -d odoo4u_training --no-http < scripts/training_scenarios.py
docker compose stop web
docker compose run --rm -T web odoo -d odoo4u_training -u x4u_account --stop-after-init   # the Focus tree (until the pilot has it)
./private/ata/run_ata_load.sh odoo4u_training        # ATA's Focus books Jan-Sep 2026 (private files, not in Git)
docker compose run --rm -T web odoo shell -d odoo4u_training --no-http < scripts/training_accounting.py
docker compose up -d
```
- Accounting in training (2026-11-24): 4U on the Focus account tree (x4u_account 18.0.1.10.0) with
  20 customers in every situation (`scripts/training_accounting.py`), and a second company
  **ATA SAIF ZONE** with its Focus books (admin and the Accountant only; files in
  `/opt/odoo4u/private/ata`, chmod 600). The pilot `odoo4u` has the tree since 18.0.1.11.0
  (2026-11-24, Phase 1 after the UAT: average cost, cost of sales at the delivery, serials; the
  owner's OK "Yes, deploy"). Check every report:
  `docker compose run --rm -T -e X4U_COMPANY="ATA SAIF ZONE" -e X4U_DATE_TO=2026-09-30 web odoo shell -d odoo4u_training --no-http < scripts/accounting_reports_check.py`
- After the pilot starts: drop it and put `dbfilter = ^odoo4u$`, `list_db = False` back (done
  2026-11-28).

## The names of the systems (2026-12-25)

The user: `focus` is **4U / 2026** (the whole of 2026 is loaded on it, then closed) and `odoo4u` is
**4U / 2027** (the work of 4U from next year). The database names stay. The name shows in the navbar and
on the login page: `x4u_theme.system_name` (x4u_theme 1.3), a system parameter. Not
`x4u_theme.environment_label`: that one is the training database's and tells people to practise freely.
The company of `focus` is named "4U / 2026" too; the legal name on `odoo4u` is not touched.

## The comparison database (2026-12-14, temporary)

A month of Focus loaded in the database `focus`, to compare the reports with the accountants. It has its
own address and its own Odoo process (`web-focus`, `compose.focus.yaml`, `deploy/focus.caddy`); the pilot's
login, database and process are not touched. Not in the nightly backup: the data is loaded by scripts in
the git-ignored `private/focus/`. Its scheduled jobs are off (the pilot's cron process sees every database).

Remove it when the comparison is done:

```bash
docker compose rm -sf web-focus
docker compose exec -T db dropdb -U odoo focus
docker compose exec -T web rm -rf /var/lib/odoo/filestore/focus
# .env: take compose.focus.yaml out of COMPOSE_FILE and delete FOCUS_DOMAIN, then
docker compose up -d caddy
```

## ATA SAIF ZONE (2026-12-22)

The second company on the same server and code, in its own database `ata` with its own address and
Odoo process (`web-ata`, `compose.ata.yaml`, `deploy/ata.caddy`), its scheduled jobs on. Built with
`scripts/create-db.ps1 -Database ata -CompanyName 'ATA SAIF ZONE' -Modules <the default list without
x4u_generator, x4u_setup_4u, x4u_job_order, x4u_roles>`, then `-i x4u_ata`; admin's password copied from
odoo4u's admin (its hash, never shown) before the site opened; the 716 items and stock from Focus by the
git-ignored `private/ata/stock/load_items.py`. In the nightly backup (02:45, below).

Its letterhead (x4u_ata 1.1): copy `ata-letterhead.png`, `ata-letterhead.json` and `ata-logo.png` to
`/opt/odoo4u/private/branding/` (owner uid 100, chmod 600), then `docker compose run --rm -T -v
/opt/odoo4u/private/branding:/tmp/x4u_branding:ro web odoo shell -d ata --no-http <
scripts/set_ata_letterhead.py`. The TRN prints once it is on the company (Settings > Companies > Tax ID).

## Every day
- 02:30 `deploy/backup-daily.sh` (root crontab): `scripts/backup.ps1` → `/opt/odoo4u/backups`,
  kept 14 days. 02:45 the same for ATA (`deploy/backup-daily.sh ata`, since 2026-12-22). Plus Hetzner's daily server image.

## Common jobs (on the server, `cd /opt/odoo4u`)
```bash
docker compose ps
docker compose logs -f --tail 100 web
# Update to the latest main (after a backup):
deploy/backup-daily.sh && git pull --recurse-submodules && docker compose build web \
  && docker compose stop web && docker compose run --rm -T web odoo -d odoo4u -u <modules> --stop-after-init \
  && docker compose up -d
# The generator catalog (spec x4u_generator_datasheet v0.3), again whenever a price list or the
# website changes. On the PC: python scripts/fetch_datasheets.py && python scripts/generator_catalog.py,
# then copy private/datasheets/catalog.json to /opt/odoo4u/private/datasheets/ (owner uid 100 = the
# container's odoo user, chmod 600), and here:
docker compose run --rm -T -v /opt/odoo4u/private/datasheets:/tmp/x4u_catalog:ro web \
  odoo shell -d odoo4u --no-http < scripts/import_generators.py
# The 4U letterhead of every document (x4u_reports): copy private/branding/letterhead.json,
# 4u-logo-hq.png, hi-light.png and letterhead-brands.png to /opt/odoo4u/private/branding/
# (owner uid 100, chmod 600), then (it also sets the "4U Letterhead" layout and its A4 paper, and
# the company's TRN from letterhead.json, so the invoices print "Tax Invoice" - x4u_account §26)
docker compose run --rm -T -v /opt/odoo4u/private/branding:/tmp/x4u_branding:ro web \
  odoo shell -d odoo4u --no-http < scripts/set_letterhead.py
# Start the pilot again (the user, 2026-11-25): delete every movement (orders, receipts, stock,
# serials, Job Orders, invoices, bills, payments, entries), numbering from 1, the setup kept.
# After a backup, with web stopped; first without X4U_RESET_COMMIT=1 (a dry run that reports).
docker compose run --rm -T -e X4U_RESET_DB=odoo4u -e X4U_RESET_COMMIT=1 web \
  odoo shell -d odoo4u --no-http < scripts/reset_movements.py
# A user's forgotten password (the owner types the new one):
pwsh scripts/reset-password.ps1 -Database odoo4u -Login <login>
# Change the domain: edit ODOO_DOMAIN in .env, then
docker compose up -d caddy
```

## Still to do
- The real outgoing email (SMTP of the company mailbox): until then Odoo sends nothing.
- The company subdomain instead of the temporary address (an A record to the server's IPv4).
- A copy of the nightly backup outside Hetzner (e.g. a Hetzner Storage Box or the owner's PC).
