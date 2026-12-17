# Pi-hole blocklists

[![LinkCheck](https://github.com/modem7/pihole-adlists/actions/workflows/linkcheck.yml/badge.svg)](https://github.com/modem7/pihole-adlists/actions/workflows/linkcheck.yml)
[![Last commit](https://img.shields.io/github/last-commit/modem7/pihole-adlists)](https://github.com/modem7/pihole-adlists/commits/master)
[![Licence](https://img.shields.io/github/license/modem7/pihole-adlists)](LICENSE)
[![Issues](https://img.shields.io/github/issues/modem7/pihole-adlists)](https://github.com/modem7/pihole-adlists/issues)
[![Stars](https://img.shields.io/github/stars/modem7/pihole-adlists?style=flat)](https://github.com/modem7/pihole-adlists/stargazers)

Ready-made blocklists for [Pi-hole](https://pi-hole.net/), covering adverts, tracking, malware and scam sites. They are the lists I use myself.

**New to Pi-hole?** Pi-hole blocks unwanted websites for every device on your home network. It decides what to block using *blocklists* (also called *adlists*): web addresses of files that name unwanted domains. This repository is a collection of those addresses, so you do not have to find them yourself.

## Choose how to add them

| | Good for | You need |
|---|---|---|
| [**Copy and paste**](#copy-and-paste) | Most people, especially beginners | A web browser |
| [**The sync script**](#keep-it-up-to-date-with-the-script) | Keeping Pi-hole in step when the lists here change | Python 3.11 or later |

Also on this page: [something stopped working](#something-stopped-working), [what is included](#what-is-included), [list sizes](#list-sizes), [contributing](#contributing).

## Copy and paste

These steps and screenshots are for Pi-hole **v6**. You need Pi-hole already installed ([installation guide](https://docs.pi-hole.net/main/basic-install/)).

### 1. Copy the list addresses

Open one of these, then select all (`Ctrl+A`, or `Cmd+A` on a Mac) and copy.

- [**Standard list**](https://raw.githubusercontent.com/modem7/pihole-adlists/master/Blocklist.txt): what I use. Millions of domains.
- [**Light list**](https://raw.githubusercontent.com/modem7/pihole-adlists/master/light.txt): a few well-known lists, less likely to break websites. A good first choice, or for older hardware.

### 2. Add them to Pi-hole

Open your Pi-hole web page (usually <http://pi.hole/admin>) and log in. Click **Lists** in the menu, paste into the **Address** box, then click **Add blocklist**.

![The Lists page, with the Address box filled in and the Add blocklist button highlighted](docs/images/1-add-lists.png)

> Pi-hole may then say *Some blocklists could not be added*. That is normal if a list is already there, and Pi-hole includes the StevenBlack list when it is installed. The others are still added.

### 3. Update gravity

Adding a list does not download it. *Gravity* is Pi-hole's name for its database of blocked domains. Click **Tools > Update Gravity**, then **Update**.

![The Update Gravity page showing a success message](docs/images/2-update-gravity.png)

This can take several minutes. Leave the page open until it shows **Success!**. That is it: your network is now using the lists.

<details>
<summary>Prefer the command line?</summary>

```bash
pihole -g
```

If Pi-hole runs in Docker, use `docker exec <container name> pihole -g`.

</details>

## Something stopped working?

Blocklists sometimes block something you want.

1. Click **Query Log** in Pi-hole, try the website or app again, and look for domains marked as blocked.
2. To see which list is responsible, search for the domain under **Tools > Search Lists**.
3. Click **Domains**, enter the domain, then click **Add to allowed domains**.

![The Domains page, with a domain entered and the Add to allowed domains button highlighted](docs/images/4-allow-domain.png)

If you think the block is a mistake, [tell me](https://github.com/modem7/pihole-adlists/issues/new/choose) so it can be looked at.

## Keep it up to date with the script

Copy and paste is a one-off: it does not pick up later changes to the lists here. `sync.py` does. Run it on any computer that can reach your Pi-hole (v6). It needs no extra packages; [uv](https://docs.astral.sh/uv/) works too (`uv run sync.py`).

### 1. Create an app password

This is a separate password for programs. In Pi-hole, open **Settings > Web interface / API**, switch **Basic** to **Expert** at the top right, then click **Configure app password**. Copy the password before you enable it, as it is shown only then.

![The API settings page in Expert mode, with Configure app password highlighted](docs/images/3-app-password.png)

### 2. Download and configure

```bash
git clone https://github.com/modem7/pihole-adlists.git
cd pihole-adlists
cp .env.example .env
```

Open `.env` in a text editor and fill in `PIHOLE_URL` and `PIHOLE_APP_PASSWORD`.

### 3. Preview, then apply

See what would change. Nothing is altered:

```bash
python3 sync.py
```

Apply it. This also updates gravity:

```bash
python3 sync.py --apply
```

If you already pasted the lists in, add `--adopt` to both commands so the script manages them.

<details>
<summary>All options, what the script may change, several Pi-holes and scheduling</summary>

| Option | Effect |
|---|---|
| `--adopt` | Start managing lists you already have whose URL is in this repository |
| `--profile light\|standard\|strict` | Choose a profile (default `standard`) |
| `--insecure` | Accept a self-signed certificate on `https://` |
| `--local FILE` | Use a different private overlay file |
| `--gravity` | With `--apply`, update gravity even if nothing changed |
| `--export` | Write `lists.toml`, `Blocklist.txt` and `light.txt` from your Pi-hole (for maintaining a fork) |

**What it may change.** Lists and domains it adds get `[pihole-adlists]` in their comment. It only disables or removes entries with that marker, so anything you added yourself is left alone. A marked entry is disabled if the chosen profile does not include it, and removed once it leaves the repository. Entries from `local.toml` are marked `[pihole-adlists:local]` instead, and a run without that file leaves them in place. If you disable a marked list by hand, the next `--apply` enables it again.

**Several Pi-holes:** set `PIHOLE_URL=http://one,http://two`, with one password for all or one each in the same order.

**Scheduling.** For example, a weekly run from cron, pulling the latest lists first:

```cron
30 4 * * 1 cd /path/to/pihole-adlists && git pull --ff-only -q && python3 sync.py --apply >> sync.log 2>&1
```

A scheduled run applies whatever the repository holds that week, including removals.

</details>

## What is included

| Category | What it blocks | Why | Sources include |
|---|---|---|---|
| `ads` | Advert servers | Less clutter and bandwidth | StevenBlack, AdAway, AdGuard, EasyList, Peter Lowe, Disconnect |
| `tracking` | Analytics and telemetry | Privacy | EasyPrivacy, NoTrack, WindowsSpyBlocker, Block List Project |
| `malware` | Malware, ransomware and cryptomining hosts | Protects devices that cannot protect themselves | RPiList, Prigent, ShadowWhisperer, NoTrack |
| `phishing-scam` | Phishing, fraud, scam and spam sites | Stops people reaching them | Phishing Army, KADhosts, Block List Project, StopForumSpam |

[`lists.toml`](lists.toml) describes every list: what it is, its upstream project, its licence, its profiles and how likely it is to cause false positives. The lists are maintained by other people and each has its own licence and terms. Some are for non-commercial use only; check before using them at work.

## Profiles

With the script, pick one using `--profile`.

| Profile | Lists | For |
|---|---|---|
| `light` | A few well-maintained, low-risk lists | A household that must not see breakage |
| `standard` | Everything in `Blocklist.txt` | The default |
| `strict` | Currently the same as `standard` | Room for more aggressive lists |

`fp_risk` in `lists.toml` is a judgement, not a measurement. The one list marked `high` is the YouTube advert list, which can stop videos playing.

## Your own additions

- [`allowlist.txt`](allowlist.txt) (exact domains) and [`regex-deny.txt`](regex-deny.txt) are curated by hand, synced by `sync.py` and never written by `--export`.
- For your own entries, copy `local.example.toml` to `local.toml`. It is ignored by git, applied by `sync.py` and never written back to the repository.

## List sizes

How many domains each list holds, and how many it alone provides.

<details>
<summary>Show the table</summary>

<!-- stats:start -->
Measured 2026-12-17: 55 lists, 4,243,277 distinct domains in the standard profile. *Only here* counts domains that no other list in the profile has.

| List | Category | Domains | Only here | False positive risk |
|---|---|---:|---:|---|
| [AdAway](https://adaway.org/hosts.txt) | ads | 6,538 | 0 | low |
| [AdAway (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/adaway.org/list.txt) | ads | 6,538 | 0 | low |
| [AdGuard DNS filter (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/adguard-simplified/list.txt) | ads | 205,269 | 23,105 | low |
| [anudeepND adservers](https://raw.githubusercontent.com/anudeepND/blacklist/master/adservers.txt) | ads | 42,358 | 0 | low |
| [anudeepND adservers (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/anudeepnd-adservers/list.txt) | ads | 42,358 | 0 | low |
| [Dan Pollock's hosts (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/someonewhocares.org/list.txt) | ads | 13,118 | 23 | medium |
| [Disconnect: ads](https://s3.amazonaws.com/lists.disconnect.me/simple_ad.txt) | ads | 2,699 | 0 | low |
| [EasyList (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/easylist/list.txt) | ads | 47,879 | 33 | low |
| [Firebog: AdGuard DNS](https://v.firebog.net/hosts/AdguardDNS.txt) | ads | 190,478 | 3,603 | low |
| [Firebog: Admiral](https://v.firebog.net/hosts/Admiral.txt) | ads | 1,653 | 32 | medium |
| [Firebog: EasyList](https://v.firebog.net/hosts/Easylist.txt) | ads | 51,631 | 2 | low |
| [Just Domains: AdGuard DNS](https://justdomains.github.io/blocklists/lists/adguarddns-justdomains.txt) | ads | 48,993 | 12,847 | low |
| [Just Domains: EasyList](https://justdomains.github.io/blocklists/lists/easylist-justdomains.txt) | ads | 22,045 | 100 | low |
| [MVPS hosts (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/winhelp2002.mvps.org/list.txt) | ads | 8,730 | 7 | low |
| [Peter Lowe's list (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/pgl.yoyo.org/list.txt) | ads | 3,581 | 16 | low |
| [Prigent: ads](https://v.firebog.net/hosts/Prigent-Ads.txt) | ads | 4,269 | 1,079 | medium |
| [StevenBlack extras (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/stevenblack/list.txt) | ads | 3,127 | 175 | low |
| [StevenBlack unified hosts](https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts) | ads | 90,754 | 2,374 | low |
| [StevenBlack: UncheckyAds](https://raw.githubusercontent.com/StevenBlack/hosts/master/data/UncheckyAds/hosts) | ads | 9 | 0 | low |
| [YouTube adverts](https://raw.githubusercontent.com/kboghdady/youTube_ads_4_pi-hole/master/youtubelist.txt) | ads | 16,256 | 16,244 | high |
| [Block List Project: tracking](https://blocklistproject.github.io/Lists/tracking.txt) | tracking | 143,876 | 81,768 | medium |
| [Disconnect: tracking](https://s3.amazonaws.com/lists.disconnect.me/simple_tracking.txt) | tracking | 34 | 0 | low |
| [EasyPrivacy (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/easyprivacy/list.txt) | tracking | 43,595 | 35 | low |
| [Firebog: EasyPrivacy](https://v.firebog.net/hosts/Easyprivacy.txt) | tracking | 43,263 | 114 | low |
| [Just Domains: EasyPrivacy](https://justdomains.github.io/blocklists/lists/easyprivacy-justdomains.txt) | tracking | 19,116 | 1,830 | low |
| [NoTrack trackers](https://gitlab.com/quidsup/notrack-blocklists/raw/master/notrack-blocklist.txt) | tracking | 15,214 | 1,370 | medium |
| [StevenBlack: 2o7.net trackers](https://raw.githubusercontent.com/StevenBlack/hosts/master/data/add.2o7Net/hosts) | tracking | 2,030 | 0 | low |
| [WaLLy3K blacklist](https://v.firebog.net/hosts/static/w3kbl.txt) | tracking | 351 | 202 | low |
| [WindowsSpyBlocker: spy](https://raw.githubusercontent.com/crazy-max/WindowsSpyBlocker/master/data/hosts/spy.txt) | tracking | 347 | 253 | medium |
| [Block List Project: malware](https://blocklistproject.github.io/Lists/malware.txt) | malware | 2,655,820 | 2,350,508 | medium |
| [Block List Project: ransomware](https://blocklistproject.github.io/Lists/ransomware.txt) | malware | 1,904 | 3 | low |
| [Disconnect: malvertising](https://s3.amazonaws.com/lists.disconnect.me/simple_malvertising.txt) | malware | 2,734 | 1 | low |
| [Just Domains: NoCoin](https://justdomains.github.io/blocklists/lists/nocoin-justdomains.txt) | malware | 720 | 212 | low |
| [NoCoin (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/adblock-nocoin-list/list.txt) | malware | 312 | 0 | low |
| [NoTrack malware](https://gitlab.com/quidsup/notrack-blocklists/raw/master/notrack-malware.txt) | malware | 125 | 18 | low |
| [Prigent: malware](https://v.firebog.net/hosts/Prigent-Malware.txt) | malware | 239,641 | 1,362 | medium |
| [RPiList: malware](https://v.firebog.net/hosts/RPiList-Malware.txt) | malware | 761,609 | 403,237 | medium |
| [ShadowWhisperer: malware](https://raw.githubusercontent.com/ShadowWhisperer/BlockLists/master/Lists/Malware) | malware | 27,236 | 4,312 | medium |
| [Badd Boyz Hosts (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/mitchellkrogza-badd-boyz-hosts/list.txt) | phishing-scam | 1,384 | 2 | medium |
| [Block List Project: fraud](https://blocklistproject.github.io/Lists/fraud.txt) | phishing-scam | 285,200 | 235,466 | medium |
| [Block List Project: phishing](https://blocklistproject.github.io/Lists/phishing.txt) | phishing-scam | 190,215 | 180,187 | medium |
| [Block List Project: scam](https://blocklistproject.github.io/Lists/scam.txt) | phishing-scam | 8,527 | 1,798 | medium |
| [eth-phishing-detect (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/eth-phishing-detect/list.txt) | phishing-scam | 1,071 | 879 | low |
| [FadeMind spam (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/fademind-add.spam/list.txt) | phishing-scam | 57 | 0 | low |
| [FadeMind: spam](https://raw.githubusercontent.com/FadeMind/hosts.extras/master/add.Spam/hosts) | phishing-scam | 57 | 0 | low |
| [KADhosts](https://raw.githubusercontent.com/PolishFiltersTeam/KADhosts/master/KADhosts.txt) | phishing-scam | 62,603 | 1,476 | medium |
| [KADhosts (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/kadhosts/list.txt) | phishing-scam | 61,686 | 0 | medium |
| [Matomo referrer spam (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/matomo.org-spammers/list.txt) | phishing-scam | 2,355 | 991 | low |
| [Phishing Army (extended)](https://phishing.army/download/phishing_army_blocklist_extended.txt) | phishing-scam | 150,965 | 17,462 | low |
| [RPiList: phishing](https://v.firebog.net/hosts/RPiList-Phishing.txt) | phishing-scam | 153,858 | 3,188 | medium |
| [Spam404 (hmirror)](https://raw.githubusercontent.com/hectorm/hmirror/master/data/spam404.com/list.txt) | phishing-scam | 8,140 | 0 | medium |
| [StevenBlack: KADhosts copy](https://raw.githubusercontent.com/StevenBlack/hosts/master/data/KADhosts/hosts) | phishing-scam | 60,271 | 348 | low |
| [StevenBlack: risky hosts](https://raw.githubusercontent.com/StevenBlack/hosts/master/data/add.Risk/hosts) | phishing-scam | 2,189 | 0 | low |
| [StevenBlack: spam](https://raw.githubusercontent.com/StevenBlack/hosts/master/data/add.Spam/hosts) | phishing-scam | 57 | 0 | low |
| [StopForumSpam: toxic domains](https://www.stopforumspam.com/downloads/toxic_domains_whole.txt) | phishing-scam | 87,584 | 50,931 | medium |
<!-- stats:end -->

Regenerate with `python3 tools/health.py --update-readme`.

</details>

## Things to be aware of

- These are links to adlists, not lists of domains. Pi-hole fetches each list's latest content when it updates Gravity.
- [LinkCheck](.github/workflows/linkcheck.yml) checks that the URLs respond when `Blocklist.txt` changes. A [weekly health check](.github/workflows/health.yml) also flags unreachable or empty lists, lists with no update in a year and archived upstream projects, and keeps one issue labelled `list-health` up to date.

## Contributing

Found a dead list, a false positive or a list worth adding? [Open an issue](https://github.com/modem7/pihole-adlists/issues/new/choose), or see [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

This repository is under the [MIT Licence](LICENSE). That covers the repository itself, not the third-party lists it links to.
