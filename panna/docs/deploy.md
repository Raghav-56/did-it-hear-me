# Putting Kaan on a server

Browsers only allow the microphone over https, so a public copy needs a domain and a certificate. Caddy gets the certificate by itself.

1. Point a DNS record, for example `panna.example.com`, at the server.
2. On the server, clone the repository, copy `.env.example` to `.env` and add the key.
3. `docker compose up --build -d`. Kaan listens on `127.0.0.1:8000`, which is not reachable from outside.
4. Add this to the Caddyfile and reload Caddy:

   ```
   panna.example.com {
       reverse_proxy 127.0.0.1:8000
   }
   ```

5. Open the address on a phone, allow the microphone and read the sample page.

**Letting only some people read.** Reading, listening and questions use your credit. To keep a public copy for people you choose, make a long random code and put its SHA-256 in `.env`:

```bash
code="kaan-$(openssl rand -hex 12)"; echo "$code"   # keep this somewhere safe
printf %s "$code" | sha256sum                       # goes in PANNA_ACCESS_CODES_SHA256
```

People type the code in the app, or follow `https://panna.example.com/?code=THE-CODE`, which opens Kaan and takes the code out of the address bar. Several hashes can stand side by side, with commas between them. Take one out and restart, and everyone who used that code is locked out again. Kaan doesn't log addresses, but check that your proxy's log doesn't keep the `code` part either.

Everyone else still sees the home page and the video. The total for the day, `PANNA_DAILY_LIMIT_RS`, holds for people with a code too. The "Ask Raghav for access" link in `static/app.js` points at this repository's issues, so change it to yours.

**Behind Cloudflare's proxy** (an orange cloud on the DNS record), every visitor reaches Caddy from one of Cloudflare's addresses, so strangers would share one spending limit. Pass on the real address instead:

```
panna.example.com {
    reverse_proxy 127.0.0.1:8000 {
        header_up X-Forwarded-For {http.request.header.CF-Connecting-IP}
    }
}
```

Use this version only with the proxy on. Without it the header is empty, and all visitors look like one. Someone who finds the server's own address could send a made-up header and slip past the limit for one visitor, but not past the daily limit. To close that too, let only [Cloudflare's addresses](https://www.cloudflare.com/ips/) reach ports 80 and 443.

If port 8000 is taken, set `PANNA_PORT` in `.env` and use the same number in the Caddyfile.

The database and cached speech are in the `panna-data` volume. `docker compose logs panna` shows any refusal from Sarvam with its status code.
