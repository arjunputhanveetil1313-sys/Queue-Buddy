[README.md](https://github.com/user-attachments/files/36834749/README.md)
<p align="center">
  <img width="130" src="static/buddy.svg" alt="Queue Buddy waving">
</p>

<h1 align="center">Queue Buddy</h1>

<p align="center">A free, self-hosted QR waiting list for barbers, clinics and repair shops.</p>
<p align="center"><strong>Python · Flask · SQLite · Vanilla JavaScript · MIT</strong></p>

A customer scans the sign at the door, taps **Join the line** and gets a numbered ticket. Their phone shows the current ticket, people waiting ahead and an estimated wait. Staff manage the line from a browser. No customer account, name or phone number is required.

## Quick start

Install [Python](https://www.python.org/downloads/) 3.11 or newer with pip. The project was tested on Python 3.12. Extract the ZIP and open a terminal in the folder containing `app.py`. The commands below work without activating the virtual environment.

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

If Windows does not recognize `py`, use `python` for the first command.

### macOS or Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Stop the server with **Ctrl+C**. To start again, repeat only the last command. The database is created automatically. No Node.js, API keys or external QR service are required.

## Try it in a minute

1. Choose **Try live demo**. Studio Cuts starts with #021 in service and two people waiting.
2. Open **Customer view** in a second tab. Choose **Join the line** to get #024.
3. Return to the staff tab. Click **Finish & call next** once to call #022. The customer now has one waiting person ahead.
4. Call #023, then #024. The ticket page displays **It’s your turn!**.

Each demo belongs to its original browser and expires after one hour. The homepage QR opens a sample customer experience. **Use the dashboard QR for your actual business.**

## Set up your business

1. Choose **Create a queue**. Enter a public business name, typical minutes per customer, a unique queue ID and a staff password of at least 10 characters. Save the ID and password securely. There is no email recovery.
2. Sign in at `/login` to return to the dashboard. Staff sessions last up to 12 hours. Use **Sign out** on shared devices.
3. Choose **Show QR code** to print a sign or save the PNG. You can also copy the customer link, such as `/q/studio-cuts`. Anyone with this link can join while the queue is open.
4. Verify that the link works on a second device before displaying the sign.

| Staff control | Effect |
| --- | --- |
| Add walk-in | Issues a numbered ticket for someone without a phone. Give them the number and call it aloud. |
| Call next | Moves the first waiting ticket into service. |
| Finish & call next | Completes the current visit and calls the next ticket in one transaction. |
| Finish | Completes the current visit without calling anyone. Use this if a called customer is absent. |
| Remove | Cancels a waiting ticket after confirmation. |
| Pause joins / Resume joins | Controls new arrivals while staff continue serving the existing line. |
| Edit | Changes the business name and minutes per customer. The queue URL stays the same. |

## Test with a phone on the same Wi-Fi

A QR containing `localhost` or `127.0.0.1` only works on the server computer. For a private test, connect both devices to the same trusted network. Stop the original server, then run one of these commands.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe app.py --lan
```

**macOS or Linux**

```bash
.venv/bin/python app.py --lan
```

Open the computer’s Wi-Fi address on the staff computer, for example `http://192.168.1.25:8000`. Replace the example IP with your own. The terminal may show several addresses. On Windows, run `ipconfig` and look for the Wi-Fi adapter’s IPv4 address. On macOS or Linux, check the active Wi-Fi connection in network settings.

Log in using the Wi-Fi address, then scan the dashboard QR with the phone. If it fails, open the address manually on the phone. Check that both devices can reach each other and that the private network firewall permits TCP 8000. Guest Wi-Fi may isolate devices.

The LAN option listens on all IPv4 interfaces using plain HTTP. Use test credentials on a trusted network. Do not expose this port directly to the internet. A local phone loses access if it switches to cellular data or leaves the network.

## How it works

- One staff account and one service position per queue. A single installation can host several queues.
- Tickets are issued in order. Numbers increase across days and restarts. There is no automatic daily reset. The oldest waiting ticket is called first.
- A signed browser cookie identifies the customer's ticket. Use the same browser, device and site address to return. Clearing cookies or changing browsers loses access. One browser can hold one active ticket per queue. Use a private window or another device to simulate a second customer.
- Visible pages poll the server every four seconds and refresh when brought back into view. The app shows an on-page call. It does not send SMS, push or background alerts.
- **Waiting ahead** counts other waiting tickets before yours. **Estimated wait** also counts the customer in service. With two people ahead, one being served and five minutes per visit, the estimate is 15 minutes. It assumes a full service interval for the current visit. It is not a countdown.
- SQLite transactions serialize changes. If two staff members act on the same version of the line, the second sees a warning and should review the updated state. Each line allows up to 300 waiting tickets.
- The `instance/` folder contains the database and session signing secret. Keep it private and back it up securely with the server stopped. Keep it out of Git. Closed tickets are pruned as the last issued number advances beyond 500 numbers. Demo queues are removed during subsequent rate-limited requests after expiry.

## Configuration and hosting

| Setting | Default | Purpose |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | Server bind address. The optional `--lan` switch overrides this with `0.0.0.0`. |
| `PORT` | `8000` | TCP port. |
| `PUBLIC_URL` | Current request origin | Canonical origin for customer links and QR images. Use a full HTTPS origin without a path in production. HTTPS enables Secure cookies. |

For an internet-facing installation, run a single application instance using the included Waitress server. Put it behind an HTTPS reverse proxy. Mount persistent writable storage at `instance/`. Use the domain root. For example, on a Unix host with a local proxy forwarding to port 8000, replace the example domain before starting.

```bash
PUBLIC_URL=https://queue.example.com .venv/bin/python app.py
```

Use the public HTTPS address in the browser when this setting is active. Regenerate signs after changing the origin or queue ID. GitHub hosts the repository. A running Python server is required for shared queue data and QR generation. Static hosting alone cannot run this project.

**Scope for public use.** Registration and demos are public by default. The app includes basic per-IP limits on registration, login, demo access and ticket actions. Behind a proxy, requests may share its IP. Plan proxy-level access controls, rate limits and abuse prevention before opening registration. Review backups, session handling, logging and privacy obligations for your deployment. Use generic public business names. Never enter patient details, appointment reasons, repair records or other sensitive information. Queue Buddy is a general waiting list and has not been assessed for clinical compliance.

## Tests

From the repository root, with dependencies installed, run the command for your platform.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Tests use temporary databases. They cover staff access, simultaneous joins, cookie handling, waiting order, removal, cancellation, pause and resume, stale staff actions, restart persistence, QR generation and isolated demos.

## Files

| Path | Purpose |
| --- | --- |
| `app.py` | Flask routes, SQLite schema, ticket rules, QR images and server entry point |
| `requirements.txt` | Python dependencies |
| `static/index.html` | Page structure and homepage |
| `static/app.js` | Staff, demo and customer interfaces |
| `static/styles.css` | Responsive layout and print styles |
| `static/logo.svg`, `static/buddy.svg` | Brand icon and ticket mascot |
| `static/dm-sans.woff2`, `static/OFL.txt` | Local DM Sans font and its license |
| `tests/test_queue.py` | Automated backend tests |
| `.gitignore` | Excludes secrets, local databases, caches and virtual environments |
| `LICENSE` | MIT license |

## Publish your own GitHub repository

Create an empty repository named `queue-buddy` on GitHub. Leave its README, license and .gitignore options unchecked. Install Git, open the extracted folder and replace `YOUR-USERNAME` below with your GitHub username.

```bash
git init
git add .
git status --short
git commit -m "Initial release of Queue Buddy"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/queue-buddy.git
git push -u origin main
```

Before committing, check that `instance/` and `.venv/` are absent from the staged files. If you cloned an existing repository, use its existing Git configuration.

## License

Queue Buddy code and illustrations are released under the [MIT License](LICENSE). The bundled [DM Sans](https://github.com/googlefonts/dm-fonts) Latin variable font comes from `@fontsource-variable/dm-sans` 5.3.1 and remains under the [SIL Open Font License 1.1](static/OFL.txt).
