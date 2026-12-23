# Security policy

[Nederlands](#beveiligingsbeleid)

## Supported versions

Security fixes are released for the latest stable version only. Upgrade to the
[latest release](https://github.com/Dantdmnl/ProxyPermit/releases/latest) to
receive them. Development builds (`-dev`) and the experimental protected
cluster are not meant for production, but reports about them are welcome.

## Report a vulnerability

Report it privately through
[GitHub private vulnerability reporting](https://github.com/Dantdmnl/ProxyPermit/security/advisories/new).
Do not open a public issue for it.

Please include:

- the ProxyPermit version, and whether the node is standalone or part of a cluster;
- what an attacker needs, such as network access or an account with a given role;
- the steps to reproduce it, preferably on a test installation;
- the impact you expect.

Remove passwords, keys, pairing codes, real addresses and log lines about
people before you send anything. Test only on systems you own or may test.

There is no guaranteed response time. The fix and the advisory are published
together, and you are credited if you want to be.

## Scope

In scope: the management console, the installer and its privileged helpers,
policy synchronization, update verification and the release files.

Report problems in Tinyproxy, Keepalived, Pacemaker or your Linux distribution
to those projects. If ProxyPermit configures them unsafely, report that here.

For hardening advice, read the
[administrator guide](https://dantdmnl.github.io/ProxyPermit/en/administration/).

---

## Beveiligingsbeleid

Beveiligingsoplossingen verschijnen alleen voor de nieuwste stabiele versie.

Meld een kwetsbaarheid vertrouwelijk via
[GitHub private vulnerability reporting](https://github.com/Dantdmnl/ProxyPermit/security/advisories/new)
en niet in een openbaar issue. Nederlands of Engels is allebei goed. Vermeld de
versie, wat een aanvaller nodig heeft, de stappen om het probleem na te doen en
de gevolgen. Haal wachtwoorden, sleutels, koppelcodes, echte adressen en
logregels over personen eerst weg. Test alleen op systemen die van jou zijn of
waarvoor je toestemming hebt.

Er is geen gegarandeerde reactietijd. De oplossing en de melding worden samen
gepubliceerd, met naamsvermelding als je dat wilt.
