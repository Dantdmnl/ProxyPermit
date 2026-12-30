# Start here

[Nederlands](../nl/README.md) · [ProxyPermit on GitHub](https://github.com/Dantdmnl/ProxyPermit)

ProxyPermit helps you manage a Tinyproxy server through a web interface. You choose which
devices may use the proxy and which websites they may reach, and you can see what
happens in the logs. With two servers, one takes over when the other fails.

## What do you want to do?

| Your situation | Start with |
| --- | --- |
| I have a console address and an account | [First steps](getting-started.md) |
| I want to add a website, import rules or change settings | [Using the console](user-guide.md) |
| I want to block or allow lists of domains that others maintain | [Filter lists](filter-lists.md) |
| I want browsers and devices to use the proxy | [Set up devices](device-setup.md) |
| I want Ansible, a ticket system or a script to manage rules | [Manage rules with a script](scripts.md) |
| I want to install, update or remove ProxyPermit | [Installation](installation.md) |
| I want to check dependencies or platform coverage | [Requirements and tested platforms](requirements.md) |
| I want to know what each account may do | [Users and roles](roles.md) |
| I manage a server: backups, updates, sign-in and HTTPS | [Administrator guide](administration.md) |
| I want two servers to take over from each other | [High availability](high-availability.md) |
| I want to prevent both servers from being active at once | [Protected HA](protected-ha.md) (experimental) |
| I want to look around first, without a server | [Demo on your own computer](layout.md#try-the-console-without-a-server) |
| Something is not working | [Troubleshooting](troubleshooting.md) |
| I need to recover a server or cluster over SSH | [Recovery commands](recovery.md) |
| I found a security problem | [Report it privately](https://github.com/Dantdmnl/ProxyPermit/security/policy) |
| I do not recognize a technical term | [Terms explained](glossary.md) |

## Two addresses

ProxyPermit has two addresses that are easy to confuse:

- **The console** is the website where you manage settings. You open it in your browser
  and sign in.
- **The proxy** is the address that devices use to reach websites, usually on port 3128.

An account for the console does not set up the proxy on a device. See [Set up devices](device-setup.md).

## For contributors

- [Maintain the project](maintenance.md) covers regular work, tests, dependencies and security reports.
- [Try the console without a server](layout.md#try-the-console-without-a-server) on your own computer.
- [Try the VM lab](vm-lab.md) before changing a live installation.
- [Architecture](architecture.md) and [source layout](layout.md) explain the code.
- [Releases and CI](releases.md) covers checks and packaging.
- [Documentation website](documentation-site.md) explains previewing and publishing.
- [Verification](verification.md) records what has actually been tested.
- [Roadmap](planned-work.md) shows what is available, experimental and planned.

These pages follow `main`, including work that has not been released yet.
For an older version, consult the documentation shipped with that release.
