# Putting Panna on a server

Browsers only allow the microphone over https, so a public copy needs a domain and a certificate. Caddy gets the certificate by itself.

1. Point a DNS record, for example `panna.example.com`, at the server.
2. On the server, clone the repository, copy `.env.example` to `.env` and add the key.
3. `docker compose up --build -d`. Panna listens on `127.0.0.1:8000`, which is not reachable from outside.
4. Add this to the Caddyfile and reload Caddy:

   ```
   panna.example.com {
       reverse_proxy 127.0.0.1:8000
   }
   ```

5. Open the address on a phone, allow the microphone and read the sample page.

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
