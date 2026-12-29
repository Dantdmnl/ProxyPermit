# Set up devices

[Nederlands](../nl/apparaten-instellen.md) · [Documentation](README.md)

A device uses the proxy only when it knows the address. You can enter that address on every device, or let devices fetch the settings
from ProxyPermit. With the second way you change the proxy later in one place.

| Your situation | Go to |
| --- | --- |
| Computers, phones and tablets with a browser | [Let devices fetch the settings](#let-devices-fetch-the-settings) |
| Many computers at once | [Hand out the address centrally](#hand-out-the-address-centrally) |
| Servers, scripts and command line tools | [Enter the proxy by hand](#enter-the-proxy-by-hand) |
| Something does not work | [Solve problems](#solve-problems) |

!!! important "The firewall decides, not the device"

    These settings show devices the way. They do not stop anyone who removes them. If the filter must always apply, let your firewall
    allow traffic to the internet only from the proxy.

## Let devices fetch the settings

ProxyPermit offers a small file with the address of the proxy and your exceptions: a *PAC file*. Windows, macOS, Linux desktops, iOS,
Android and all common browsers can read it. This is off by default, because it opens TCP port 80.

You need the role system administrator.

1. Open **Settings → Console → Automatic device setup** and choose **Set up**.
2. Check the **address of the proxy**. Enter the name or IP address that your devices use. With two servers, this is the virtual IP. Without
   a port number, the file always contains the port that Tinyproxy uses.
3. Enter what devices must reach **without the proxy**, such as your own websites. The private networks are already there.
4. Choose **Save** and confirm with your password.
5. If the server has a firewall, allow TCP port 80 for the networks of your devices, for example:

   ```bash
   sudo ufw allow from 192.0.2.0/24 to any port 80 proto tcp comment 'ProxyPermit device setup'
   ```

6. Enter the address that the card shows, such as `http://proxy.example.com/proxy.pac`, on your devices. **Where do I enter this address?**
   shows the place in each system.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Automatic device setup with the address for devices and the exceptions](../assets/en/device-setup.png){ loading=lazy width="851" height="813" }
<figcaption>The address at the top is all that a device needs.</figcaption>
</figure>

A device reads the file again after a few minutes, or when the browser or the network connection starts again.

### Exceptions

| You enter | Without the proxy |
| --- | --- |
| `office.example.com` | This name and everything below it, such as `mail.office.example.com` |
| `10.0.0.0/8` | Addresses in this network, such as `http://10.0.0.5`. It does not count for names that lead to such an address |
| nothing | Names without a dot, such as `intranet`, never use the proxy |

### When the proxy does not answer

By default, a device then has no internet, so that the filter always applies. With **Let devices go to the internet without the proxy
when it does not answer**, it continues without a filter. This only works if your firewall lets the device through.

### With two servers

Set this up on node A, with the virtual IP or a name for it. Node B takes over the settings within a minute and offers the same file, so the
address keeps working after a failover. Allow port 80 in the firewall of both servers.

### What others can see

The file is not encrypted and anyone who reaches port 80 can read it: the address of the proxy and your exceptions. Allow only your own
networks. A small separate service answers on this port. It has no access to rules or accounts and offers nothing else, except the
[redirect to https://](management-https.md#send-http-to-https) if you use that.

Do you already have a web server that every device reaches? Choose **Download file** and offer it there with the type
`application/x-ns-proxy-autoconfig`. Download it again after a change.

## Hand out the address centrally

| Devices | How |
| --- | --- |
| Windows in a domain | Group Policy: **User Configuration → Preferences → Windows Settings → Registry**. Set the text value `AutoConfigURL` in `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Internet Settings` |
| Windows with Intune | A profile from the **Settings catalog**. Search for *proxy* and enter the address of the setup script |
| Edge and Chrome | They follow Windows or macOS. Do not set them separately, unless they need another proxy |
| Firefox | Follows the system. If you manage it yourself: the policy `Proxy` with `"Mode": "autoConfig"` and `"AutoConfigURL"` |
| iPhone, iPad, Mac and Android | The network or proxy profile in your device management |

### Devices that search by themselves

Some systems look for `http://wpad.your-domain/wpad.dat`, or ask the DHCP server for the address (option 252). ProxyPermit offers the file
under that name too. We recommend handing out the full address instead: with automatic detection, anyone who can answer
for the name `wpad` in your network decides which proxy your devices use. Windows DNS servers block that name for this reason.

## Enter the proxy by hand

Most command line tools and services do not read a PAC file. Enter the address and port themselves.

| System | Setting |
| --- | --- |
| Linux, most tools | In `/etc/environment`: `http_proxy=http://proxy.example.com:3128`, the same for `https_proxy`, and `no_proxy=localhost,127.0.0.1,.office.example.com` |
| Debian and Ubuntu, packages | In `/etc/apt/apt.conf.d/80proxy`: `Acquire::http::Proxy "http://proxy.example.com:3128";` and the same line for `https` |
| Docker | In `/etc/docker/daemon.json`: `"proxies": {"http-proxy": "http://proxy.example.com:3128", "https-proxy": "http://proxy.example.com:3128"}` |
| Windows services | `netsh winhttp set proxy proxy-server="proxy.example.com:3128" bypass-list="*.office.example.com"` |

The address of the proxy starts with `http://`, also for `https_proxy`. The connection to an HTTPS website stays encrypted from the
device to that website.

## Solve problems

| What you see | What to do |
| --- | --- |
| The card says that another program uses port 80 | Stop that program, or download the file and offer it with that program. ProxyPermit tries again every 30 seconds |
| A device does not find the file | Open the address in a browser on that device. No answer: check the firewall on port 80. The console on another port says nothing about this |
| The file opens, but the proxy is not used | Close the browser completely and open it again. Check the exceptions, and whether another policy sets a proxy |
| Every website gives an error | Check whether the device may use the proxy: add its network under **Proxy configuration → Allow a client network** |
| An internal website goes through the proxy | A network counts for addresses only. Add the name of the website to the exceptions |
| The console itself does not open any more | Add the name or address of the console to the exceptions |
