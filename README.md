# Pi-hole blocklists

[![LinkCheck](https://github.com/modem7/pihole-adlists/actions/workflows/linkcheck.yml/badge.svg)](https://github.com/modem7/pihole-adlists/actions/workflows/linkcheck.yml)
[![Last commit](https://img.shields.io/github/last-commit/modem7/pihole-adlists)](https://github.com/modem7/pihole-adlists/commits/master)
[![Licence](https://img.shields.io/github/license/modem7/pihole-adlists)](LICENSE)
[![Issues](https://img.shields.io/github/issues/modem7/pihole-adlists)](https://github.com/modem7/pihole-adlists/issues)
[![Stars](https://img.shields.io/github/stars/modem7/pihole-adlists?style=flat)](https://github.com/modem7/pihole-adlists/stargazers)

The adlist URLs I use with [Pi-hole](https://github.com/pi-hole/pi-hole) to block malware, phishing, spam, advertising and tracking domains.

- [What is included](#what-is-included)
- [Usage](#usage)
- [Things to be aware of](#things-to-be-aware-of)
- [Contributing](#contributing)
- [Licence](#licence)

## What is included

[`Blocklist.txt`](Blocklist.txt) holds one adlist URL per line. The lists are maintained by other people, including:

| Source | Project |
|---|---|
| AdAway | [adaway.org](https://adaway.org/) |
| The Block List Project | [blocklistproject/Lists](https://github.com/blocklistproject/Lists) |
| Disconnect | [disconnect.me](https://disconnect.me/) |
| The Firebog | [firebog.net](https://firebog.net/) |
| hmirror | [hectorm/hmirror](https://github.com/hectorm/hmirror) |
| Just Domains | [justdomains/blocklists](https://github.com/justdomains/blocklists) |
| NoTrack | [quidsup/notrack-blocklists](https://gitlab.com/quidsup/notrack-blocklists) |
| Phishing Army | [phishing.army](https://phishing.army/) |
| StevenBlack hosts | [StevenBlack/hosts](https://github.com/StevenBlack/hosts) |

See [`Blocklist.txt`](Blocklist.txt) for the full set. Each list has its own licence and terms.

## Usage

1. Open the [raw blocklist](https://raw.githubusercontent.com/modem7/pihole-adlists/master/Blocklist.txt) and copy all of it.
2. In the Pi-hole web interface, open **Lists** (called **Adlists** in Pi-hole v5).
3. Paste the URLs into the **Address** box and add them as blocklists.
4. Update Gravity from **Tools > Update Gravity**, or run:

   ```bash
   pihole -g
   ```

<details>
<summary>Screenshots (Pi-hole v5)</summary>

Adding the lists:

![Adding adlists in the Pi-hole web interface](https://github.com/modem7/pihole-adlists/assets/4349962/438ff833-ae5f-4504-a836-a88a1b87232b)

Updating Gravity:

![Updating Gravity in the Pi-hole web interface](https://github.com/modem7/pihole-adlists/assets/4349962/c9a7ce05-359f-4764-a5f1-8abdf1e40106)

</details>

## Things to be aware of

- These are links to adlists, not lists of domains. Pi-hole fetches each list's latest content when it updates Gravity.
- The set of URLs here changes only when I update my own lists. There is no other automation to keep your Pi-hole in step with this repository.
- Blocking lists can produce false positives. If something stops working, check the Pi-hole query log and allow the domain.
- The [LinkCheck workflow](.github/workflows/linkcheck.yml) checks that the URLs respond when `Blocklist.txt` changes. It does not check how recently a list was updated. Dead links are removed when found.

## Contributing

Found a dead list, a false positive or a list worth adding? [Open an issue](https://github.com/modem7/pihole-adlists/issues/new/choose), or see [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

This repository is under the [MIT Licence](LICENSE). That covers the repository itself, not the third-party lists it links to.
